r"""The autonomous loop.

`run_cycle()` is called every 30-60 minutes (cron / systemd timer / GitHub Actions / the dashboard's
scheduler thread). Each stage has its own interval and is isolated: an error in one stage is logged and
notified, the other stages still run. A file lock prevents two cycles from overlapping.

Video lifecycle:
planned -> scripted -> rendered -> ready -> (uploading) -> scheduled -> published
                         |             \-> qc_failed (auto-retry once, then waits for you)
                         \-> failed (after 3 attempts)            cancelled (by you, never deleted)
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, costs, db

UTC = timezone.utc
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MAX_ATTEMPTS = 3
SHORTS_PER_LONG = 3


# ------------------------------------------------------------------ helpers
def slug(text: str, n: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:n].rstrip("-") or "video"


def video_dir(vid: str) -> Path:
    p = config.data_dir() / "videos" / vid
    p.mkdir(parents=True, exist_ok=True)
    return p


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


@contextmanager
def lock(name: str = "cycle", stale_hours: float = 3):
    path = config.data_dir() / f"{name}.lock"
    fh = open(path, "a+")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        age = time.time() - path.stat().st_mtime
        fh.close()
        raise RuntimeError(f"another {name} is running (lock age {age / 60:.0f} min)")
    try:
        os.utime(path)
        yield
    finally:
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()


def due(stage: str, every_hours: float) -> bool:
    last = db.get_setting(f"last_run:{stage}")
    return not last or datetime.now(UTC) - datetime.fromisoformat(last) >= timedelta(hours=every_hours) - timedelta(minutes=5)


def mark(stage: str):
    db.set_setting(f"last_run:{stage}", db.now())


def job(video_id: str | None, stage: str):
    jid = db.ex("INSERT INTO jobs(video_id,stage,status,started_at) VALUES(?,?,?,?)",
                (video_id, stage, "running", db.now()))

    def done(status="ok", error="", detail=None):
        db.ex("UPDATE jobs SET status=?, finished_at=?, error=?, detail=? WHERE id=?",
              (status, db.now(), error[:2000], json.dumps(detail or {}, default=str), jid))
    return done


# ------------------------------------------------------------------ calendar
def upcoming_slots(days: int) -> list[tuple[datetime, str]]:
    tz = ZoneInfo(config.get("channel.timezone_audience", "America/New_York"))
    now_l = datetime.now(tz)
    out = []
    for d in range(days + 1):
        day = (now_l + timedelta(days=d)).date()
        for kind in ("long", "short"):
            s = config.get(f"schedule.{kind}")
            if not s or DAYS[day.weekday()] not in s.get("days", []):
                continue
            hh, mm = (int(x) for x in s["time"].split(":"))
            n = int(config.get("schedule.shorts_per_day", 1)) if kind == "short" else 1
            for k in range(n):
                t = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz) + timedelta(hours=4 * k)
                if t > now_l + timedelta(hours=2):
                    out.append((t.astimezone(UTC), kind))
    return sorted(out)


def _taken_slots() -> set[str]:
    return {r["slot_at"] for r in db.q("SELECT slot_at FROM videos WHERE slot_at IS NOT NULL "
                                        "AND status NOT IN ('cancelled','failed')")}


def _new_video(kind: str, slot: datetime, title: str, pillar: str, idea_id=None, parent_id=None) -> str:
    tz = ZoneInfo(config.get("channel.timezone_audience", "America/New_York"))
    # slot_at is always stored as UTC ISO (seconds precision) so string comparisons and the
    # "is this slot taken" checks match. A time without an offset means the audience time zone.
    slot = (slot if slot.tzinfo else slot.replace(tzinfo=tz)).astimezone(UTC).replace(microsecond=0)
    base = f"{slot.astimezone(tz):%Y-%m-%d}-{kind}-{slug(title, 36)}"
    vid, i = base, 2
    while db.q1("SELECT 1 FROM videos WHERE id=?", (vid,)):
        vid, i = f"{base}-{i}", i + 1
    db.ex("INSERT INTO videos(id,idea_id,kind,pillar,title,status,slot_at,dir,parent_id,created_at,updated_at) "
          "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
          (vid, idea_id, kind, pillar, title, "planned", slot.isoformat(), str(video_dir(vid)), parent_id,
           db.now(), db.now()))
    return vid


def plan() -> list[str]:
    """Fill every free publishing slot in the planning horizon with a video."""
    from .research import ideas
    horizon = int(config.get("automation.produce_ahead_days", 3)) + 4
    taken = _taken_slots()
    created = []
    for slot, kind in upcoming_slots(horizon):
        if slot.isoformat() in taken:
            continue
        if kind == "long":
            recent = [r["pillar"] for r in db.q("SELECT pillar FROM videos WHERE kind='long' "
                                                 "AND status NOT IN ('cancelled','failed') ORDER BY slot_at DESC LIMIT 2")]
            idea = ideas.pick("long", recent if len(set(recent)) == 1 else [])
            if not idea:
                db.log("warn", "plan", "idea pool empty for long videos")
                continue
            vid = _new_video("long", slot, idea["title"], idea["pillar"], idea_id=idea["id"])
            ideas.mark(idea["id"], "planned")
        else:
            parent = db.q1(
                "SELECT v.id, v.title, v.pillar FROM videos v WHERE v.kind='long' "
                "AND v.status NOT IN ('cancelled','failed','qc_failed') AND v.slot_at <= ? AND v.slot_at >= ? "
                "AND (SELECT COUNT(*) FROM videos s WHERE s.parent_id=v.id AND s.status NOT IN ('cancelled','failed')) < ? "
                "ORDER BY v.slot_at DESC LIMIT 1",
                (slot.isoformat(), (slot - timedelta(days=21)).isoformat(), SHORTS_PER_LONG))
            if parent:
                vid = _new_video("short", slot, parent["title"], parent["pillar"], parent_id=parent["id"])
            else:
                idea = ideas.pick("short")
                if not idea:
                    continue
                vid = _new_video("short", slot, idea["title"], idea["pillar"], idea_id=idea["id"])
                ideas.mark(idea["id"], "planned")
        taken.add(slot.isoformat())
        created.append(vid)
    if created:
        db.log("info", "plan", f"planned {len(created)} video(s)", {"ids": created})
    return created


# ------------------------------------------------------------------ production
def _load_script(v: dict) -> dict | None:
    p = Path(v["dir"]) / "script.json"
    return json.loads(p.read_text()) if p.exists() else None


def _save_script(v: dict, script: dict):
    (Path(v["dir"]) / "script.json").write_text(json.dumps(script, indent=1, ensure_ascii=False))


def _checked(v: dict, sc: dict) -> dict:
    """Fact-check a script, keeping it on disk first so a budget pause can resume from the check."""
    from .production import script as S
    sc["id"], sc["kind"] = v["id"], v["kind"]
    _save_script(v, dict(sc, _pending_factcheck=True))
    sc = S.fact_check(sc, v["id"], save=lambda x: _save_script(v, dict(x, id=v["id"], kind=v["kind"])))
    sc["id"], sc["kind"] = v["id"], v["kind"]
    return sc


def stage_script(v: dict) -> dict:
    from .production import script as S
    from .research import ideas
    pending = _load_script(v)
    if pending and pending.get("_pending_factcheck"):
        # written (or repaired) and paid for in an earlier run; only the fact-check is missing
        sc = _checked(v, pending)
        _save_script(v, sc)
        db.update_video(v["id"], status="scripted", title=sc.get("chosen_title") or v["title"])
        return sc
    if v["kind"] == "short" and v.get("parent_id"):
        parent = db.get_video(v["parent_id"])
        pscript = _load_script(parent) if parent else None
        if not pscript:
            raise RuntimeError(f"parent {v['parent_id']} has no script yet")
        taken = [json.loads(Path(s["dir"], "script.json").read_text()).get("headline", "")
                 for s in db.q("SELECT dir FROM videos WHERE parent_id=? AND id!=?", (v["parent_id"], v["id"]))
                 if Path(s["dir"], "script.json").exists()]
        sc = S.derive_short(pscript, len(taken), v["id"], taken)
    else:
        idea = db.q1("SELECT * FROM ideas WHERE id=?", (v["idea_id"],)) if v.get("idea_id") else {"title": v["title"], "topic": v["title"], "pillar": v["pillar"]}
        if idea.get("keywords") and isinstance(idea["keywords"], str):
            idea["keywords"] = json.loads(idea["keywords"])
        nxt = db.q1("SELECT title FROM videos WHERE kind='long' AND slot_at > ? AND status NOT IN ('cancelled','failed') "
                    "ORDER BY slot_at LIMIT 1", (v["slot_at"] or "",))
        if not nxt:
            pk = ideas.pick("long")
            nxt = {"title": pk["title"]} if pk else None
        sc = S.write_script(idea, v["kind"], nxt["title"] if nxt else "", v["id"])
        sc = _checked(v, sc)
    sc["id"], sc["kind"] = v["id"], v["kind"]
    _save_script(v, sc)
    db.update_video(v["id"], status="scripted", title=sc.get("chosen_title") or v["title"])
    return sc


def stage_render(v: dict, script: dict) -> dict:
    from .production import assemble
    render = assemble.produce(script, v["dir"], v["kind"], v["id"])
    db.update_video(v["id"], status="rendered")
    return render


def build_meta(v: dict, script: dict, render: dict) -> dict:
    from .production import script as S
    chapters = render.get("chapters", []) if v["kind"] == "long" else []
    if v["kind"] == "long":
        desc = S.build_description(script, chapters)
    else:
        cfg = config.load()["channel"]
        parent = db.get_video(v["parent_id"]) if v.get("parent_id") else None
        link = ""
        if parent and parent.get("youtube_id") and not parent["youtube_id"].startswith("DRYRUN"):
            link = f"Full breakdown: https://youtu.be/{parent['youtube_id']}"
        srcs = "Sources: " + "; ".join(s["name"] for s in script.get("sources", [])[:3])
        desc = "\n\n".join(x for x in [script.get("description_intro", ""), link, srcs,
                                         f"{cfg['disclaimer']} {cfg['ai_disclosure']}",
                                         " ".join((script.get("hashtags") or [])[:2] + ["#Shorts"])] if x)
        desc = re.sub(r"[<>]", "", desc)[:4900]
    title = script.get("chosen_title") or v["title"]
    if v["kind"] == "short":
        title = (script.get("headline") or title)[:95]
    return {"title": title, "title_options": script.get("title_options", []), "description": desc,
            "tags": script.get("tags", []), "video_path": render["video"], "thumbnails": render.get("thumbnails", []),
            "thumbnail_variants": script.get("thumbnail_variants", []), "thumbnail_choice": 0,
            "srt_path": render.get("srt"), "pinned_comment": script.get("pinned_comment", ""),
            "chapters": chapters, "duration": render.get("duration"), "end_screen_next": script.get("end_screen_next", "")}


def stage_qc(v: dict, script: dict, render: dict) -> dict:
    from .production import qc
    meta = build_meta(v, script, render)
    res = qc.check(v, script, render, meta)
    status = "ready" if res["passed"] else "qc_failed"
    db.update_video(v["id"], status=status, meta=meta, qc=res, title=meta["title"],
                    error="" if res["passed"] else "; ".join(res["errors"])[:500])
    return res


def _video_cost(vid: str) -> float:
    r = db.q1("SELECT COALESCE(SUM(usd),0) s FROM costs WHERE video_id=?", (vid,))
    return round(r["s"], 4)


def produce_one(vid: str) -> str:
    v = db.get_video(vid)
    before = v["attempts"] or 0
    attempts = before + 1
    db.update_video(vid, attempts=attempts)
    status = v["status"]
    try:
        script = _load_script(v)
        if status in ("planned", "qc_failed") or script is None:
            if script is not None and script.get("_pending_factcheck"):
                done = job(vid, "factcheck")
                script = _checked(v, script)
                _save_script(v, script)
                if status == "planned":
                    db.update_video(vid, status="scripted", title=script.get("chosen_title") or v["title"])
                done()
            elif status == "qc_failed" and script is not None:
                from .production import script as S
                done = job(vid, "repair")
                old_fc = script.get("_factcheck") or {}
                problems = list(v["qc"].get("errors", []))
                problems += [f"FACT ERROR: '{i['claim']}' -> correction: {i.get('correction', '')} ({i.get('evidence_url', '')})"
                             for i in old_fc.get("items", []) if i.get("status") == "wrong"]
                manual = script.get("_manual", False)
                script = S.repair(script, problems, v["kind"], vid)
                script["id"], script["kind"] = vid, v["kind"]
                if old_fc.get("inherited_from_parent"):
                    script["_factcheck"] = old_fc            # a Short cut from a checked long video
                elif v["kind"] == "long" or old_fc.get("items") or not manual:
                    script = _checked(v, script)             # every repaired script is checked again
                _save_script(v, script)
                done()
            else:
                done = job(vid, "script")
                script = stage_script(v)
                done()
            v = db.get_video(vid)
        render_json = Path(v["dir"]) / "render.json"
        if v["status"] in ("scripted", "qc_failed") or not render_json.exists():
            done = job(vid, "render")
            render = stage_render(v, script)
            done(detail={"duration": render["duration"]})
        else:
            render = json.loads(render_json.read_text())
        done = job(vid, "qc")
        res = stage_qc(db.get_video(vid), script, render)
        done("ok" if res["passed"] else "fail", "; ".join(res["errors"]), res)
        db.update_video(vid, cost_usd=_video_cost(vid), attempts=0 if res["passed"] else attempts)
        if res["passed"]:
            db.log("info", "produce", f"{vid}: READY ({render['duration'] / 60:.1f} min, ${_video_cost(vid):.2f})")
        else:
            lvl = "error" if attempts >= 2 else "warn"
            db.log(lvl, "produce", f"{vid}: QC failed: {'; '.join(res['errors'])[:300]}")
        return "ready" if res["passed"] else "qc_failed"
    except costs.BudgetExceeded as e:
        db.update_video(vid, attempts=before)   # a budget pause is not a failed try
        db.log("warn", "produce", f"{vid}: paused by budget guard (continues when the budget allows): {e}")
        return "budget"
    except Exception as e:
        failed = attempts >= MAX_ATTEMPTS
        db.update_video(vid, status="failed" if failed else db.get_video(vid)["status"], error=str(e)[:500])
        db.log("error" if failed else "warn", "produce", f"{vid}: {type(e).__name__}: {e}",
               {"trace": traceback.format_exc()[-3000:]})
        return "error"


def _production_queue(ahead: int) -> list:
    """Videos that the produce stage would work on now (no side effects)."""
    limit = (datetime.now(UTC) + timedelta(days=ahead)).isoformat()
    rows = db.q("SELECT id, kind, parent_id, status, attempts FROM videos WHERE status IN ('planned','scripted','rendered','qc_failed') "
                "AND slot_at <= ? ORDER BY CASE kind WHEN 'long' THEN 0 ELSE 1 END, slot_at LIMIT 20", (limit,))
    out = []
    for r in rows:
        if r["status"] == "qc_failed" and (r["attempts"] or 0) >= 2:
            continue  # waits for a human decision in the dashboard
        if r["parent_id"]:
            p = db.get_video(r["parent_id"])
            if not p or p["status"] in ("planned",):
                continue
        out.append(r)
    return out


def needs_render() -> bool:
    """True when this run will produce a video (used by GitHub Actions to install ffmpeg only when needed)."""
    force = bool(db.get_setting("force_produce", False))
    return bool(_production_queue(60 if force else int(config.get("automation.produce_ahead_days", 3))))


def produce_due() -> list[tuple[str, str]]:
    ahead = int(config.get("automation.produce_ahead_days", 3))
    cap = int(config.get("automation.max_videos_per_cycle", 2))
    force = bool(db.get_setting("force_produce", False))
    if force:
        ahead, cap = 60, 1
    if not shutil.which("ffmpeg"):
        if _production_queue(ahead):
            db.log("info", "produce", "ffmpeg is not installed in this run; production waits for the next run")
        return []
    if force:
        db.set_setting("force_produce", False)
    out = []
    for r in _production_queue(ahead):
        if len(out) >= cap:
            break
        res = produce_one(r["id"])
        out.append((r["id"], res))
        if res == "budget":
            break
    return out


# ------------------------------------------------------------------ publishing
def publish_ready() -> list[str]:
    from .publishing import youtube
    if not youtube.configured() and not config.get("automation.dry_run", False):
        if not db.get_setting("yt_not_configured_notified"):
            db.log("action", "publish", "YouTube henüz bağlı değil: videolar 'hazır' durumunda bekliyor. "
                   "Panelde Ayarlar > Google ile bağla (README adım 2 ve 6).")
            db.set_setting("yt_not_configured_notified", True)
        return []
    window = int(config.get("publishing.upload_window_days", 7))
    limit = (datetime.now(UTC) + timedelta(days=window)).isoformat()
    done = []
    for v in sorted(db.videos("ready"), key=lambda x: x["slot_at"] or ""):
        if (v["slot_at"] or "") > limit:
            continue
        if costs.quota_used() + 2300 > costs.YT_DAILY_QUOTA:
            db.log("info", "publish", "daily YouTube quota nearly used; continuing tomorrow")
            break
        if v["slot_at"] and _dt(v["slot_at"]) < datetime.now(UTC) - timedelta(hours=1):
            # slot passed (e.g. channel was not connected): move to the next free slot of the same kind
            free = [s for s, k in upcoming_slots(14) if k == v["kind"] and s.isoformat() not in _taken_slots()]
            if free:
                db.update_video(v["id"], slot_at=free[0].isoformat())
                db.log("info", "publish", f"{v['id']}: slot passed, moved to {free[0]:%Y-%m-%d %H:%M} UTC")
                v = db.get_video(v["id"])
        if v["kind"] == "short":  # refresh the description so it links to the (now uploaded) long video
            script = _load_script(v)
            render = json.loads((Path(v["dir"]) / "render.json").read_text())
            meta = build_meta(v, script, render)
            meta["thumbnail_choice"] = v["meta"].get("thumbnail_choice", 0)
            db.update_video(v["id"], meta=meta)
        dj = job(v["id"], "upload")
        try:
            yid = youtube.upload(v["id"])
            dj(detail={"youtube_id": yid})
            done.append(v["id"])
        except costs.BudgetExceeded as e:
            dj("fail", str(e))
            break
        except Exception as e:
            dj("fail", str(e))
            db.log("error", "publish", f"{v['id']}: upload failed: {e}")
        if len(done) >= 3:
            break
    return done


def sync_youtube():
    from .publishing import youtube
    if not youtube.configured():
        return
    youtube.channel_info()
    n = youtube.sync_status()
    if n:
        db.log("info", "publish", f"{n} video(s) are now public")


# ------------------------------------------------------------------ housekeeping
def cleanup_storage():
    """Delete local MP4s of videos that are public for 14+ days (YouTube keeps the master). Scripts,
    metadata, captions and thumbnails are kept forever as project memory. Other channels' public
    data that was not refreshed in 30 days is deleted (YouTube API Services policy)."""
    from .research import competitors
    competitors.purge_stale(30)
    keep = int(config.get("storage.keep_days", 14))
    cutoff = (datetime.now(UTC) - timedelta(days=keep)).isoformat()
    freed = 0
    for v in db.videos("published"):
        if (v.get("published_at") or "9999") < cutoff:
            for f in Path(v["dir"]).glob("*.mp4"):
                freed += f.stat().st_size
                f.unlink()
    if freed:
        db.log("info", "storage", f"freed {freed / 1e6:.0f} MB of published video files")
    total, used, free = shutil.disk_usage(config.data_dir())
    if free < 3e9:
        db.log("warn", "storage", f"low disk space: {free / 1e9:.1f} GB free")


# ------------------------------------------------------------------ cycle
def _stages():
    from . import community, notify, report
    from .analytics import fetch, monetization, optimize
    from .research import competitors, ideas, trends
    weekday = datetime.now(UTC).weekday()
    return [
        # name, function, every N hours, needs automation enabled
        ("telegram_commands", notify.process_commands, 0, False),
        ("sync_youtube", sync_youtube, 0, False),  # 2 quota units; every run, so a video that just went public gets its comment
        ("ideas", ideas.ensure_pool, 12, True),
        ("plan", plan, 1, True),
        ("produce", produce_due, 0, True),
        ("publish", publish_ready, 0, True),
        ("analytics", fetch.sync, 12, False),
        ("optimize", optimize.run, 24, True),
        ("ypp", monetization.progress, 24, False),
        ("comments", community.run, 6, False),
        ("trends", lambda: trends.refresh(weekly_scan=(weekday == 0)), 24, True),
        ("competitors", competitors.refresh, 24 * 7, False),
        ("cleanup", cleanup_storage, 24, False),
        ("report", report.maybe_send, 0, False),
        ("notify", notify.flush, 0, False),
    ]


def run_cycle(only: list[str] | None = None) -> dict:
    db.init()
    results = {}
    try:
        with lock():
            enabled = bool(config.get("automation.enabled", True))
            for name, fn, every, needs_enabled in _stages():
                if only and name not in only:
                    continue
                if needs_enabled and not enabled:
                    continue
                if not only and every and not due(name, every):
                    continue
                t0 = time.time()
                try:
                    results[name] = fn()
                    mark(name)
                except Exception as e:
                    results[name] = f"error: {e}"
                    db.log("error", name, f"{type(e).__name__}: {e}", {"trace": traceback.format_exc()[-3000:]})
                if time.time() - t0 > 2:
                    db.log("info", "cycle", f"stage {name} took {time.time() - t0:.0f}s")
            db.set_setting("last_cycle", {"at": db.now(), "enabled": enabled,
                                          "results": {k: (v if isinstance(v, (int, str, float, type(None))) else str(v)[:200])
                                                      for k, v in results.items()}})
    except RuntimeError as e:
        db.log("info", "cycle", str(e))
        results["skipped"] = str(e)
    return results

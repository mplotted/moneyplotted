"""Learning loop: turns analytics into decisions.

- Dynamic baselines per format (median of the channel's own last N videos, not universal thresholds)
- Winners/losers -> pillar weights (bounded, smoothed; no change before enough data)
- Low-CTR long videos -> automatic title/thumbnail swap experiment, reverted if it does worse
- Retention curves -> which openings and scene types keep viewers -> "insights" fed to the script writer
- Winners -> follow-up ideas
"""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timedelta, timezone

from .. import config, db
from .fetch import latest_metrics

MIN_VIDEOS_FOR_WEIGHTS = 6


def _age_hours(v) -> float:
    if not v.get("published_at"):
        return 0
    t = datetime.fromisoformat(v["published_at"].replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - t).total_seconds() / 3600


def score(m: dict, kind: str) -> float:
    """Composite performance: views, depth of viewing, subscriber conversion."""
    views = m.get("views") or 0
    pct = (m.get("avg_view_pct") or 0) / 100
    subs = (m.get("subs_gained") or 0) - (m.get("subs_lost") or 0)
    conv = subs / max(views, 1) * 1000
    if kind == "short":
        return views * (0.6 + pct) + conv * 50
    return views * (0.5 + pct) * (1 + conv / 5)


def baselines() -> dict:
    lm = latest_metrics()
    out = {}
    for kind in ("long", "short"):
        vids = [v for v in db.videos("published", kind) if v["id"] in lm][: int(config.get("analytics.baseline_window", 12))]
        sc = [score(lm[v["id"]], kind) for v in vids]
        ctr = [lm[v["id"]]["ctr"] for v in vids if lm[v["id"]].get("ctr")]
        out[kind] = {"n": len(vids), "score": statistics.median(sc) if sc else None,
                     "ctr": statistics.median(ctr) if ctr else None}
    db.set_setting("baselines", out)
    return out


def classify() -> list[dict]:
    lm, base = latest_metrics(), baselines()
    res = []
    for v in db.videos("published"):
        m = lm.get(v["id"])
        b = base[v["kind"]]
        if not m or not b["score"] or _age_hours(v) < 72:
            continue
        ratio = score(m, v["kind"]) / b["score"]
        label = "winner" if ratio >= 1.5 else "loser" if ratio <= 0.6 else "normal"
        res.append({"id": v["id"], "kind": v["kind"], "pillar": v.get("pillar"), "ratio": round(ratio, 2), "label": label,
                    "title": v["title"]})
    return res


def update_pillar_weights(cls: list[dict]):
    longs = [c for c in cls if c["kind"] == "long"]
    if len(longs) < MIN_VIDEOS_FOR_WEIGHTS:
        return
    pillars = config.get("content.pillars", [])
    changed = []
    for p in pillars:
        rs = [c["ratio"] for c in longs if c["pillar"] == p["key"]]
        if len(rs) < 2:
            continue
        target = max(0.3, min(2.0, statistics.median(rs)))
        new = round(0.7 * p["weight"] + 0.3 * target, 2)
        if abs(new - p["weight"]) >= 0.05:
            changed.append((p["key"], p["weight"], new))
            p["weight"] = new
    if changed:
        config.set_override("content.pillars", pillars)
        db.log_decision("optimize", "pillar weights updated: " + ", ".join(f"{k} {a}->{b}" for k, a, b in changed))


def ctr_experiments():
    """Swap title/thumbnail on low-CTR long videos; evaluate and revert if worse."""
    from ..publishing import youtube
    lm, base = latest_metrics(), db.get_setting("baselines", {})
    bctr = (base.get("long") or {}).get("ctr")
    min_imp = int(config.get("analytics.min_impressions_for_ctr_test", 1000))
    after_h = float(config.get("analytics.ctr_retitle_after_hours", 48))
    # evaluate running experiments (72h after start)
    for e in db.q("SELECT * FROM experiments WHERE decided_at IS NULL AND kind='title_thumb'"):
        start = datetime.fromisoformat(e["started_at"])
        if datetime.now(timezone.utc) - start < timedelta(hours=72):
            continue
        m = lm.get(e["video_id"])
        before = json.loads(e["before"])
        if not m or not m.get("ctr"):
            continue
        improved = m["ctr"] >= before.get("ctr", 0)
        if not improved:
            try:
                youtube.update_snippet(e["video_id"], title=before["title"])
                youtube.set_thumbnail(e["video_id"], before.get("thumb", 0))
            except Exception as ex:
                db.log("warn", "optimize", f"revert failed {e['video_id']}: {ex}")
        db.ex("UPDATE experiments SET decided_at=?, result=? WHERE id=?",
              (db.now(), "kept" if improved else "reverted", e["id"]))
        db.log_decision("experiment", f"{e['video_id']}: title/thumbnail test {'kept' if improved else 'reverted'}")
    if not bctr:
        return
    for v in db.videos("published", "long"):
        m = lm.get(v["id"])
        if not m or not m.get("ctr") or (m.get("impressions") or 0) < min_imp or _age_hours(v) < after_h:
            continue
        if db.q1("SELECT 1 FROM experiments WHERE video_id=?", (v["id"],)):
            continue
        if m["ctr"] >= 0.7 * bctr:
            continue
        opts = v["meta"].get("title_options", [])
        new_title = next((t for t in opts if t != v["title"]), None)
        cur_thumb = v["meta"].get("thumbnail_choice", 0)
        new_thumb = (cur_thumb + 1) % max(1, len(v["meta"].get("thumbnails", [])) or 1)
        if not new_title:
            continue
        try:
            youtube.update_snippet(v["id"], title=new_title)
            youtube.set_thumbnail(v["id"], new_thumb)
        except Exception as ex:
            db.log("warn", "optimize", f"retitle failed {v['id']}: {ex}")
            continue
        db.ex("INSERT INTO experiments(video_id,kind,before,after,started_at) VALUES(?,?,?,?,?)",
              (v["id"], "title_thumb", json.dumps({"title": v["title"], "thumb": cur_thumb, "ctr": m["ctr"]}),
               json.dumps({"title": new_title, "thumb": new_thumb}), db.now()))
        db.update_video(v["id"], title=new_title)
        db.log_decision("experiment", f"{v['id']}: CTR {m['ctr']:.1f}% < 70% of baseline {bctr:.1f}%, testing new title/thumbnail")


def retention_insights():
    """Relate retention to the opening scene type and find the scene types where viewers leave."""
    vids = {v["id"]: v for v in db.videos("published", "long")}
    by_open, drops = {}, {}
    for vid, v in vids.items():
        curve = db.q("SELECT ratio, watch_ratio FROM video_retention WHERE video_id=? ORDER BY ratio", (vid,))
        render = v["meta"].get("render") or {}
        starts, types = render.get("scene_starts"), render.get("scene_types")
        dur = render.get("duration")
        if len(curve) < 20 or not starts or not dur:
            continue
        at30 = next((c["watch_ratio"] for c in curve if c["ratio"] * dur >= 30), None)
        if at30 is not None:
            by_open.setdefault(types[0], []).append(at30)
        for a, b in zip(curve, curve[1:]):
            drop = (a["watch_ratio"] or 0) - (b["watch_ratio"] or 0)
            t = b["ratio"] * dur
            idx = max(i for i, s in enumerate(starts) if s <= t) if any(s <= t for s in starts) else 0
            drops.setdefault(types[idx], []).append(drop)
    new = []
    if sum(len(x) for x in by_open.values()) >= 5:
        ranked = sorted(((statistics.mean(x), k) for k, x in by_open.items() if len(x) >= 2), reverse=True)
        if len(ranked) >= 2:
            new.append(f"Openings with a '{ranked[0][1]}' scene keep {ranked[0][0] * 100:.0f}% of viewers at 0:30 vs "
                       f"{ranked[-1][0] * 100:.0f}% for '{ranked[-1][1]}'. Prefer '{ranked[0][1]}' openings.")
    if sum(len(x) for x in drops.values()) >= 100:
        worst = sorted(((statistics.mean(x), k) for k, x in drops.items() if len(x) >= 10), reverse=True)
        if worst:
            new.append(f"Viewers leave fastest during '{worst[0][1]}' scenes; keep them short and visual.")
    for text in new:
        if not db.q1("SELECT 1 FROM insights WHERE text=?", (text,)):
            db.ex("INSERT INTO insights(ts,kind,text,weight) VALUES(?,?,?,?)", (db.now(), "retention", text, 1.0))
            db.log_decision("insight", text)


def winner_followups(cls: list[dict]):
    from ..research import ideas
    for c in cls:
        if c["label"] != "winner":
            continue
        if db.q1("SELECT 1 FROM decisions WHERE kind='followup' AND summary LIKE ?", (f"%{c['id']}%",)):
            continue
        try:
            n = ideas.followups(c)
            db.log_decision("followup", f"{c['id']} is a winner ({c['ratio']}x baseline): added {n} follow-up ideas")
            db.ex("INSERT INTO insights(ts,kind,text,weight) VALUES(?,?,?,?)",
                  (db.now(), "winner", f"Winning topic/angle: '{c['title']}' ({c['ratio']}x baseline). Make more like it.", 1.2))
        except Exception as e:
            db.log("warn", "optimize", f"followups failed: {e}")


def run():
    from ..publishing import youtube
    from ..research import ideas
    cls = classify()
    update_pillar_weights(cls)
    ideas.recompute_priorities()
    if youtube.configured():
        try:
            ctr_experiments()
        except Exception as e:
            db.log("warn", "optimize", f"ctr experiments skipped: {e}")
    retention_insights()
    winner_followups(cls)
    return cls

"""Command line: python -m ytauto.cli <command>

  init                         create the database, import the 100 seed ideas, queue the ready-made first episode
  starter [--slot ISO]         queue the bundled first episode + its 3 Shorts (once; init does this)
  brand                        regenerate logo, banner, watermark... into brand/
  cycle [--only a,b]           run one automation cycle (what cron calls)
  loop [--every 1800]          run cycles forever (VPS without cron)
  dashboard [--port 8080]      mobile dashboard (+ background scheduler with --scheduler)
  status                       short status
  plan                         fill the publishing calendar
  produce [VIDEO_ID]           produce one video now (default: next due)
  needs-render                 print yes/no: will this run produce a video (GitHub Actions installs ffmpeg only then)
  import-script FILE [--slot ISO] [--kind long] [--parent ID|last]   produce a hand-made/edited script
  publish VIDEO_ID             upload a ready video now
  cancel VIDEO_ID              un-schedule (kept private, never deleted). Asks for confirmation.
  ideas generate [N] | ideas import [FILE] | ideas list
  competitors                  refresh competitor data
  trends [--web]               refresh trend radar
  analytics                    pull YouTube Analytics now
  report [daily|weekly]        print a report (and send it to Telegram with --send)
  auth-youtube [--local]       connect the channel (prints the steps for Android)
  telegram-chat-id             show chat ids that messaged your bot
  telegram-test                send example notifications to Telegram
  set KEY VALUE                change a setting (e.g. automation.enabled false)
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import config, db


def _val(s: str):
    try:
        return json.loads(s)
    except Exception:
        return s


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ytauto", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd")
    ap.add_argument("args", nargs="*")
    ap.add_argument("--only", default="")
    ap.add_argument("--every", type=int, default=1800)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--slot", default="")
    ap.add_argument("--kind", default="long")
    ap.add_argument("--parent", default="", help="for import-script: the long video a Short is cut from (an id, or last)")
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--web", action="store_true")
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--scheduler", action="store_true")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)
    db.init()
    c = a.cmd

    if c == "init":
        from .research import ideas
        print(f"database: {config.data_dir() / 'state.db'}")
        print(f"seed ideas imported: {ideas.import_seed()}")
        for line in starter(str(config.get("automation.starter_slot", "") or "")):
            print(f"queued: {line}")
    elif c == "starter":
        print("\n".join(starter(a.slot)) or "already queued")
    elif c == "brand":
        from . import brand
        brand.build_all()
    elif c == "cycle":
        from . import pipeline
        print(json.dumps(pipeline.run_cycle(a.only.split(",") if a.only else None), indent=1, default=str))
    elif c == "loop":
        from . import pipeline
        while True:
            pipeline.run_cycle()
            time.sleep(a.every)
    elif c == "dashboard":
        import uvicorn
        from .dashboard.app import create_app
        uvicorn.run(create_app(scheduler=a.scheduler), host=a.host, port=a.port, proxy_headers=True)
    elif c == "status":
        from . import report
        print(report.status_text())
    elif c == "plan":
        from . import pipeline
        print(pipeline.plan())
    elif c == "produce":
        from . import pipeline
        if a.args:
            print(pipeline.produce_one(a.args[0]))
        else:
            db.set_setting("force_produce", True)
            print(pipeline.produce_due())
    elif c == "needs-render":
        from . import pipeline
        print("yes" if pipeline.needs_render() else "no")
    elif c == "import-script":
        print(import_script(a.args[0], a.slot, a.kind, a.parent or None))
    elif c == "publish":
        from .publishing import youtube
        print(youtube.upload(a.args[0]))
    elif c == "cancel":
        if not a.yes and input(f"Un-schedule {a.args[0]} (keeps it private on YouTube)? [y/N] ").lower() != "y":
            return
        from .publishing import youtube
        youtube.cancel(a.args[0])
    elif c == "ideas":
        from .research import ideas
        sub = a.args[0] if a.args else "list"
        if sub == "generate":
            print(ideas.generate(int(a.args[1]) if len(a.args) > 1 else 20, a.kind))
        elif sub == "import":
            print(ideas.import_seed(a.args[1] if len(a.args) > 1 else None))
        else:
            for r in db.q("SELECT id, priority, pillar, kind, title FROM ideas WHERE status='new' ORDER BY priority DESC LIMIT 40"):
                print(f"{r['id']:4} {r['priority']:6.1f} {r['pillar']:15} {r['kind']:5} {r['title']}")
    elif c == "competitors":
        from .research import competitors
        print(competitors.refresh())
    elif c == "trends":
        from .research import trends
        print(trends.refresh(weekly_scan=a.web))
    elif c == "analytics":
        from .analytics import fetch, monetization
        print(fetch.sync(), json.dumps(monetization.progress(), indent=1))
    elif c == "report":
        from . import notify, report
        txt = report.weekly_text() if a.args and a.args[0] == "weekly" else report.daily_text()
        print(txt)
        if a.send:
            notify.send(txt)
    elif c == "auth-youtube":
        auth_youtube(a.local)
    elif c == "telegram-chat-id":
        from . import notify
        print(notify.chat_id_helper())
    elif c == "telegram-test":
        from . import notify
        print("sent", notify.test_message() if notify.configured() else 0)
    elif c == "set":
        config.set_override(a.args[0], _val(a.args[1]))
        print(f"{a.args[0]} = {config.get(a.args[0])}")
    else:
        ap.print_help()
        sys.exit(1)


STARTER = ["data/scripts/ep001_compound_interest.json", "data/scripts/short01_early_quitter.json",
           "data/scripts/short02_million_by_65.json", "data/scripts/short03_one_percent_fee.json"]


def starter(slot: str = "") -> list[str]:
    """Queue the bundled, hand-checked first episode and its 3 Shorts exactly once.

    They are queued as 'scripted' (no LLM cost); the normal produce stage renders and QCs them
    when their slot is near, with its usual retries. The long video takes the next free long slot
    (or --slot), the Shorts the next free Short slots after it."""
    from pathlib import Path
    if db.get_setting("starter_imported", False):
        return []
    db.set_setting("starter_imported", True)  # before importing: a crash must not queue it twice
    root = Path(__file__).resolve().parents[1]
    out = []
    for i, rel in enumerate(STARTER):
        if (root / rel).exists():
            out.append(import_script(str(root / rel), slot if i == 0 else "", parent=None if i == 0 else "last",
                                     produce=False))
    db.log("info", "starter", f"first episode queued: {len(out)} video(s)")
    return out


def import_script(path: str, slot: str = "", kind: str = "long", parent: str | None = None, produce: bool = True) -> str:
    """Produce a video from a script file (hand-written or edited). Goes through render + QC like any other."""
    from pathlib import Path

    from . import pipeline
    sc = json.loads(Path(path).read_text())
    kind = sc.get("kind", kind)
    title = sc.get("chosen_title") or sc.get("headline") or Path(path).stem
    from datetime import datetime, timezone
    if parent == "last":  # the most recently scheduled long video
        row = db.q1("SELECT id FROM videos WHERE kind='long' AND status NOT IN ('cancelled','failed') "
                    "ORDER BY slot_at DESC LIMIT 1")
        if not row:
            raise SystemExit("--parent last: no long video found; import the long video first")
        parent = row["id"]
    if slot:
        s = datetime.fromisoformat(slot.replace("Z", "+00:00"))
    else:
        # next free slot of this kind; a Short cut from a long video goes after that video's slot
        after = (db.get_video(parent) or {}).get("slot_at") if parent else None
        free = [t for t, k in pipeline.upcoming_slots(21) if k == kind and t.isoformat() not in pipeline._taken_slots()
                and (not after or t >= datetime.fromisoformat(after))]
        s = free[0] if free else datetime.now(timezone.utc)
    vid = sc.get("id") or None
    if vid and db.q1("SELECT 1 FROM videos WHERE id=?", (vid,)):
        v = db.get_video(vid)
    else:
        vid = pipeline._new_video(kind, s, title, sc.get("pillar", "math_of"), parent_id=parent)
        v = db.get_video(vid)
    sc["id"], sc["kind"] = vid, kind
    if not sc.get("_factcheck"):
        sc["_manual"] = True   # hand-written and checked by a person; the LLM fact-check did not run on it
    pipeline._save_script(v, sc)
    db.update_video(vid, status="scripted", title=title)
    # the same topic must not come back from the idea pool as a second video
    from .research import ideas
    for r in db.q("SELECT id, title FROM ideas WHERE status='new' AND kind=?", (kind,)):
        if ideas._jaccard(r["title"], title) > 0.7:
            ideas.mark(r["id"], "planned")
    if not produce:
        v = db.get_video(vid)
        return f"{vid} @ {v['slot_at'][:16]} UTC: scripted"
    return f"{vid}: {pipeline.produce_one(vid)}"


def auth_youtube(local: bool):
    from .publishing import youtube
    if not (config.secret("YT_CLIENT_ID") and config.secret("YT_CLIENT_SECRET")):
        print("Set YT_CLIENT_ID and YT_CLIENT_SECRET first (README, step 4).")
        return
    if local:
        print("Refresh token (store it as YT_REFRESH_TOKEN, never commit it):")
        print(youtube.local_auth_flow())
        return
    print("Android / no-desktop options:\n"
          "  A) Dashboard: open https://<your-dashboard>/auth/youtube and approve (recommended).\n"
          "  B) OAuth Playground: see README step 4B.\n"
          "Scopes requested: " + ", ".join(youtube.SCOPES))


if __name__ == "__main__":
    main()

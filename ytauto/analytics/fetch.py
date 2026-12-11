"""YouTube Analytics API v2: channel, per-video, retention, traffic, audience and geography data."""
from __future__ import annotations

from datetime import date, timedelta

from .. import db
from ..publishing import youtube


def _q(yta, **kw):
    try:
        return yta.reports().query(ids="channel==MINE", **kw).execute()
    except Exception as e:  # unsupported metric combos are skipped, never fatal
        db.log("warn", "analytics", f"query failed {kw.get('metrics')}/{kw.get('dimensions')}: {e}")
        return {"rows": [], "columnHeaders": []}


def _rows(res) -> list[dict]:
    cols = [c["name"] for c in res.get("columnHeaders", [])]
    return [dict(zip(cols, r)) for r in res.get("rows", []) or []]


def sync(days: int = 90) -> dict:
    if not youtube.configured():
        return {}
    yta = youtube.analytics_service()
    info = youtube.channel_info()
    today = date.today()
    start = (today - timedelta(days=days)).isoformat()
    end = today.isoformat()

    # channel per day
    res = _q(yta, startDate=start, endDate=end, dimensions="day",
             metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost")
    for r in _rows(res):
        db.ex("INSERT INTO channel_daily(day,views,minutes,subs_gained,subs_lost) VALUES(?,?,?,?,?) "
              "ON CONFLICT(day) DO UPDATE SET views=excluded.views, minutes=excluded.minutes, "
              "subs_gained=excluded.subs_gained, subs_lost=excluded.subs_lost",
              (r["day"], r["views"], r["estimatedMinutesWatched"], r["subscribersGained"], r["subscribersLost"]))
    db.ex("INSERT INTO channel_daily(day,subs,total_views) VALUES(?,?,?) ON CONFLICT(day) DO UPDATE SET "
          "subs=excluded.subs, total_views=excluded.total_views", (end, info["subs"], info["views"]))

    # per video lifetime snapshot (cumulative), stored under today's date
    ours = {v["youtube_id"]: v for v in db.videos() if v.get("youtube_id")}
    res = _q(yta, startDate="2020-01-01", endDate=end, dimensions="video", sort="-views", maxResults=200,
             metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,"
                     "subscribersGained,subscribersLost")
    imp = {}
    if (db.get_setting("analytics_impressions_retry") or "") <= end:
        try:   # impressions/CTR are not offered for every channel; when refused, ask again in a week
            raw = yta.reports().query(ids="channel==MINE", startDate="2020-01-01", endDate=end, dimensions="video",
                                      sort="-videoThumbnailImpressions", maxResults=200,
                                      metrics="videoThumbnailImpressions,videoThumbnailImpressionsClickRate").execute()
            imp = {r["video"]: r for r in _rows(raw)}
        except Exception as e:
            db.set_setting("analytics_impressions_retry", (today + timedelta(days=7)).isoformat())
            db.log("info", "analytics", f"impressions/CTR not available from the API yet; trying again in 7 days ({e})"[:300])
    n = 0
    for r in _rows(res):
        v = ours.get(r["video"])
        if not v:
            continue
        i = imp.get(r["video"], {})
        db.ex("INSERT OR REPLACE INTO video_metrics(video_id,day,views,minutes,avg_view_sec,avg_view_pct,impressions,ctr,"
              "likes,comments,shares,subs_gained,subs_lost) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (v["id"], end, r["views"], r["estimatedMinutesWatched"], r["averageViewDuration"],
               r["averageViewPercentage"], i.get("videoThumbnailImpressions"),
               i.get("videoThumbnailImpressionsClickRate"), r["likes"], r["comments"], r["shares"],
               r["subscribersGained"], r["subscribersLost"]))
        n += 1

    # retention curves for long videos older than 3 days (once per week per video)
    for v in ours.values():
        if v["kind"] != "long" or not v.get("published_at"):
            continue
        if v["published_at"][:10] > (today - timedelta(days=3)).isoformat():
            continue  # no retention data yet; the API answers a fresh video with HTTP 500
        last = db.q1("SELECT fetched_at FROM video_retention WHERE video_id=? LIMIT 1", (v["id"],))
        if last and last["fetched_at"] and last["fetched_at"] > (today - timedelta(days=7)).isoformat():
            continue
        rr = _rows(_q(yta, startDate="2020-01-01", endDate=end, dimensions="elapsedVideoTimeRatio",
                      metrics="audienceWatchRatio,relativeRetentionPerformance", filters=f"video=={v['youtube_id']}"))
        for x in rr:
            db.ex("INSERT OR REPLACE INTO video_retention(video_id,ratio,watch_ratio,rel_perf,fetched_at) VALUES(?,?,?,?,?)",
                  (v["id"], x["elapsedVideoTimeRatio"], x["audienceWatchRatio"], x.get("relativeRetentionPerformance"), end))

    # 28-day breakdowns
    s28 = (today - timedelta(days=28)).isoformat()
    for kind, dims, metric in (("traffic", "insightTrafficSourceType", "views"), ("country", "country", "views"),
                               ("device", "deviceType", "views")):
        for r in _rows(_q(yta, startDate=s28, endDate=end, dimensions=dims, metrics=metric, sort=f"-{metric}", maxResults=25)):
            db.ex("INSERT OR REPLACE INTO breakdowns(day,kind,key,value) VALUES(?,?,?,?)", (end, kind, r[dims], r[metric]))
    for r in _rows(_q(yta, startDate=s28, endDate=end, dimensions="ageGroup,gender", metrics="viewerPercentage")):
        db.ex("INSERT OR REPLACE INTO breakdowns(day,kind,key,value) VALUES(?,?,?,?)",
              (end, "demographics", f"{r['ageGroup']}|{r['gender']}", r["viewerPercentage"]))
    # revenue (only works after YPP + monetary scope; otherwise silently skipped)
    db.log("info", "analytics", f"synced {n} videos, subs={info['subs']}")
    return {"videos": n, "subs": info["subs"]}


def latest_metrics() -> dict[str, dict]:
    rows = db.q("SELECT m.* FROM video_metrics m JOIN (SELECT video_id, MAX(day) d FROM video_metrics GROUP BY video_id) x "
                "ON m.video_id=x.video_id AND m.day=x.d")
    return {r["video_id"]: r for r in rows}

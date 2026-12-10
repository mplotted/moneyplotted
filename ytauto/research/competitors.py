"""Competitor tracking through the official YouTube Data API (public data only).

Per refresh (weekly by default) and per channel: channels.list (1 unit) + playlistItems.list (1) +
videos.list (1). 21 channels ~ 63 units. Resolving an unknown handle via search.list costs 100 units,
done once per channel and cached.

Outlier score = video views / median views of that channel's recent uploads (age-adjusted).
Outliers >= 2x feed the idea generator as demand signals (topics, never copied titles).
"""
from __future__ import annotations

import re
import statistics
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .. import config, costs, db

LIST = Path(__file__).resolve().parents[2] / "data" / "competitors.yaml"


def _service():
    from googleapiclient.discovery import build
    key = config.secret("YT_API_KEY")
    if key:
        return build("youtube", "v3", developerKey=key, cache_discovery=False)
    from ..publishing import youtube
    return youtube.service()


def _exec(req, method):
    from ..publishing.youtube import _execute
    return _execute(req, method)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _iso_dur(s: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def watch_list() -> list[dict]:
    if not LIST.exists():
        return []
    items = yaml.safe_load(LIST.read_text()).get("competitors", [])
    extra = db.get_setting("competitors_extra", [])
    return items + [e for e in extra if e.get("name") not in {i["name"] for i in items}]


def resolve(yt, item: dict) -> str | None:
    cache = db.get_setting("competitor_ids", {})
    if item["name"] in cache:
        return cache[item["name"]]
    cid = None
    if item.get("handle"):
        r = _exec(yt.channels().list(part="snippet", forHandle=item["handle"]), "channels.list")
        for it in r.get("items", []):
            if _norm(item["name"])[:8] in _norm(it["snippet"]["title"]) or _norm(it["snippet"]["title"])[:8] in _norm(item["name"]):
                cid = it["id"]
    if not cid:
        r = _exec(yt.search().list(part="snippet", q=item["name"], type="channel", maxResults=3), "search.list")
        for it in r.get("items", []):
            if _norm(item["name"])[:8] in _norm(it["snippet"]["title"]):
                cid = it["snippet"]["channelId"]
                break
    if cid:
        cache[item["name"]] = cid
        db.set_setting("competitor_ids", cache)
    else:
        db.log("warn", "competitors", f"could not resolve channel '{item['name']}'")
    return cid


def purge_stale(days: int = 30) -> int:
    """YouTube API Services policy: public data of other channels is not kept for more than 30 days
    without being refreshed. Rows that were not fetched again within `days` are deleted."""
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).replace(microsecond=0).isoformat()
    n = 0
    for table, where in (("competitor_videos", "fetched_at IS NULL OR fetched_at < ?"),
                         ("competitors", "fetched_at IS NOT NULL AND fetched_at < ?")):
        n += db.q1(f"SELECT COUNT(*) c FROM {table} WHERE {where}", (cutoff,))["c"]
        db.ex(f"DELETE FROM {table} WHERE {where}", (cutoff,))
    if n:
        db.log("info", "competitors", f"deleted {n} public-data row(s) not refreshed in {days} days")
    return n


def refresh(max_videos: int = 30) -> dict:
    yt = _service()
    done, new_outliers = 0, []
    for item in watch_list():
        try:
            cid = resolve(yt, item)
            if not cid:
                continue
            r = _exec(yt.channels().list(part="snippet,statistics,contentDetails", id=cid), "channels.list")
            if not r.get("items"):
                continue
            ch = r["items"][0]
            st = ch["statistics"]
            prev = db.q1("SELECT subs FROM competitors WHERE channel_id=?", (cid,))
            db.ex("INSERT INTO competitors(channel_id,title,handle,subs,views,videos,prev_subs,fetched_at) "
                  "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(channel_id) DO UPDATE SET title=excluded.title, "
                  "subs=excluded.subs, views=excluded.views, videos=excluded.videos, "
                  "prev_subs=competitors.subs, fetched_at=excluded.fetched_at",
                  (cid, ch["snippet"]["title"], ch["snippet"].get("customUrl", item.get("handle", "")),
                   int(st.get("subscriberCount", 0)), int(st.get("viewCount", 0)), int(st.get("videoCount", 0)),
                   prev["subs"] if prev else None, db.now()))
            up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
            pl = _exec(yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=min(50, max_videos)),
                       "playlistItems.list")
            ids = [it["contentDetails"]["videoId"] for it in pl.get("items", [])]
            if not ids:
                continue
            vr = _exec(yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(ids)), "videos.list")
            vids = []
            now = datetime.now(timezone.utc)
            for v in vr.get("items", []):
                pub = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
                age_days = max(1.0, (now - pub).total_seconds() / 86400)
                views = int(v["statistics"].get("viewCount", 0))
                dur = _iso_dur(v["contentDetails"].get("duration", ""))
                # age-adjust: views grow roughly with log(age); compare like with like
                vids.append({"id": v["id"], "title": v["snippet"]["title"], "pub": v["snippet"]["publishedAt"],
                             "views": views, "dur": dur, "rate": views / (1 + 0.15 * min(age_days, 60))})
            longs = [x for x in vids if x["dur"] > 180]
            med = statistics.median([x["rate"] for x in longs]) if len(longs) >= 5 else None
            for x in vids:
                out = round(x["rate"] / med, 2) if med and x["dur"] > 180 else None
                old = db.q1("SELECT outlier FROM competitor_videos WHERE video_id=?", (x["id"],))
                db.ex("INSERT INTO competitor_videos(video_id,channel_id,title,published_at,views,duration_sec,outlier,fetched_at) "
                      "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(video_id) DO UPDATE SET views=excluded.views, "
                      "outlier=excluded.outlier, fetched_at=excluded.fetched_at",
                      (x["id"], cid, x["title"], x["pub"], x["views"], x["dur"], out, db.now()))
                if out and out >= 2 and not (old and old["outlier"] and old["outlier"] >= 2):
                    new_outliers.append(f"{ch['snippet']['title']}: {x['title']} ({out}x)")
            done += 1
        except Exception as e:  # one bad channel never stops the refresh
            db.log("warn", "competitors", f"{item['name']}: {e}")
    db.set_setting("competitors_refreshed_at", db.now())
    if new_outliers:
        db.log("info", "competitors", f"{len(new_outliers)} new outlier videos", {"outliers": new_outliers[:20]})
    return {"channels": done, "new_outliers": len(new_outliers)}


def summary() -> dict:
    chans = db.q("SELECT *, CASE WHEN prev_subs>0 THEN ROUND(100.0*(subs-prev_subs)/prev_subs,2) END growth_pct "
                 "FROM competitors ORDER BY subs DESC")
    outl = db.q("SELECT cv.*, c.title channel FROM competitor_videos cv JOIN competitors c ON c.channel_id=cv.channel_id "
                "WHERE cv.outlier>=2 ORDER BY cv.published_at DESC LIMIT 30")
    return {"channels": chans, "outliers": outl, "refreshed_at": db.get_setting("competitors_refreshed_at")}

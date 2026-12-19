"""YouTube Data API v3 publishing (official OAuth 2.0, minimum scopes).

- Resumable chunked upload with exponential backoff
- Idempotent: a video row with youtube_id is never uploaded again; after a crash mid-upload the
  uploads playlist is searched for the same title before retrying
- Scheduling via status.publishAt (only once the API project passed Google's audit; before that,
  uploads are private and you publish/schedule them in YouTube Studio)
- Thumbnails, SRT captions, playlists, first comment, AI (synthetic media) disclosure
"""
from __future__ import annotations

import json
import random
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import config, costs, db

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
TOKEN_URI = "https://oauth2.googleapis.com/token"
RETRIABLE_STATUS = {500, 502, 503, 504}


class NotConfigured(RuntimeError):
    pass


def configured() -> bool:
    return all(config.secret(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def credentials():
    from google.oauth2.credentials import Credentials
    if not configured():
        raise NotConfigured("YouTube OAuth secrets are missing (YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN)")
    creds = Credentials(token=None, refresh_token=config.secret("YT_REFRESH_TOKEN"),
                        client_id=config.secret("YT_CLIENT_ID"), client_secret=config.secret("YT_CLIENT_SECRET"),
                        token_uri=TOKEN_URI, scopes=SCOPES)
    from google.auth.transport.requests import Request
    creds.refresh(Request())
    return creds


def google_access_token() -> str:
    return credentials().token


def service():
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=credentials(), cache_discovery=False)


def analytics_service():
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", credentials=credentials(), cache_discovery=False)


def _execute(req, method: str, tries: int = 6):
    from googleapiclient.errors import HttpError
    costs.quota_take(method)
    for i in range(tries):
        try:
            return req.execute()
        except HttpError as e:
            if e.resp.status in RETRIABLE_STATUS and i < tries - 1:
                time.sleep(min(60, 2 ** i + random.random()))
                continue
            raise
        except (ConnectionError, TimeoutError, OSError):
            if i < tries - 1:
                time.sleep(min(60, 2 ** i + random.random()))
                continue
            raise


# ------------------------------------------------------------------ OAuth helpers
def auth_url(redirect_uri: str, state: str) -> str:
    from urllib.parse import urlencode
    q = {"client_id": config.secret("YT_CLIENT_ID"), "redirect_uri": redirect_uri, "response_type": "code",
         "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent", "state": state,
         "include_granted_scopes": "true"}
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(q)


def exchange_code(code: str, redirect_uri: str) -> dict:
    import requests
    r = requests.post(TOKEN_URI, data={"code": code, "client_id": config.secret("YT_CLIENT_ID"),
                                       "client_secret": config.secret("YT_CLIENT_SECRET"),
                                       "redirect_uri": redirect_uri, "grant_type": "authorization_code"}, timeout=30)
    r.raise_for_status()
    return r.json()


def local_auth_flow() -> str:
    """Desktop helper: opens a browser on the same machine and prints the refresh token."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    cfg = {"installed": {"client_id": config.secret("YT_CLIENT_ID"), "client_secret": config.secret("YT_CLIENT_SECRET"),
                         "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": TOKEN_URI,
                         "redirect_uris": ["http://localhost"]}}
    flow = InstalledAppFlow.from_client_config(cfg, SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    return creds.refresh_token


# ------------------------------------------------------------------ channel
def channel_info(yt=None) -> dict:
    yt = yt or service()
    r = _execute(yt.channels().list(part="snippet,statistics,contentDetails", mine=True), "channels.list")
    it = r["items"][0]
    info = {"id": it["id"], "title": it["snippet"]["title"],
            "subs": int(it["statistics"].get("subscriberCount", 0)),
            "views": int(it["statistics"].get("viewCount", 0)),
            "videos": int(it["statistics"].get("videoCount", 0)),
            "uploads": it["contentDetails"]["relatedPlaylists"]["uploads"]}
    db.set_setting("channel_info", info)
    return info


def find_uploaded_by_title(title: str, yt=None) -> str | None:
    yt = yt or service()
    up = (db.get_setting("channel_info") or channel_info(yt))["uploads"]
    r = _execute(yt.playlistItems().list(part="snippet", playlistId=up, maxResults=25), "playlistItems.list")
    for it in r.get("items", []):
        if it["snippet"]["title"].strip() == title.strip():
            return it["snippet"]["resourceId"]["videoId"]
    return None


def ensure_playlist(name: str, yt=None) -> str:
    pls = db.get_setting("playlists", {})
    if name in pls:
        return pls[name]
    yt = yt or service()
    r = _execute(yt.playlists().list(part="snippet", mine=True, maxResults=50), "playlists.list")
    for it in r.get("items", []):
        pls[it["snippet"]["title"]] = it["id"]
    if name not in pls:
        body = {"snippet": {"title": name, "description": f"{name} | {config.get('channel.name')}: "
                            f"{config.get('channel.slogan')}", "defaultLanguage": "en"},
                "status": {"privacyStatus": "public"}}
        r = _execute(yt.playlists().insert(part="snippet,status", body=body), "playlists.insert")
        pls[name] = r["id"]
    db.set_setting("playlists", pls)
    return pls[name]


# ------------------------------------------------------------------ upload
def upload(video_id: str) -> str:
    """Upload a 'ready' video. Returns the YouTube video id. Safe to call repeatedly."""
    from googleapiclient.http import MediaFileUpload
    v = db.get_video(video_id)
    if v is None:
        raise ValueError(video_id)
    if v.get("youtube_id"):
        return v["youtube_id"]
    meta = v["meta"]
    dry = config.get("automation.dry_run", False)
    if dry:
        db.update_video(video_id, status="scheduled", youtube_id=f"DRYRUN-{video_id}"[:60])
        db.log("info", "youtube", f"{video_id}: dry-run, upload skipped")
        return f"DRYRUN-{video_id}"
    yt = service()
    if v["attempts"] and v["attempts"] > 0:
        existing = find_uploaded_by_title(meta["title"], yt)
        if existing:
            db.update_video(video_id, youtube_id=existing, status="scheduled")
            db.log("warn", "youtube", f"{video_id}: recovered existing upload {existing}, not re-uploading")
            return existing
    db.update_video(video_id, status="uploading", attempts=(v["attempts"] or 0) + 1)

    audited = config.get("publishing.api_audited", False)
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": bool(config.get("publishing.made_for_kids", False)),
              "embeddable": True, "license": "youtube", "publicStatsViewable": True}
    if config.get("publishing.declare_synthetic_media", True):
        status["containsSyntheticMedia"] = True
    slot = v.get("slot_at")
    if audited and slot and datetime.fromisoformat(slot) > datetime.now(timezone.utc):
        status["publishAt"] = datetime.fromisoformat(slot).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    tags, total = [], 0
    for t in meta.get("tags", []):
        if total + len(t) + 1 > 480:
            break
        tags.append(t)
        total += len(t) + 1
    body = {"snippet": {"title": meta["title"], "description": meta["description"], "tags": tags,
                        "categoryId": config.get("channel.category_id", "27"), "defaultLanguage": "en",
                        "defaultAudioLanguage": "en"},
            "status": status}
    media = MediaFileUpload(meta["video_path"], mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    costs.quota_take("videos.insert")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=True)
    response, tries = None, 0
    from googleapiclient.errors import HttpError
    while response is None:
        try:
            _, response = req.next_chunk()
        except HttpError as e:
            if e.resp.status in RETRIABLE_STATUS and tries < 8:
                tries += 1
                time.sleep(min(64, 2 ** tries + random.random()))
                continue
            db.update_video(video_id, status="ready", error=f"upload failed: {e}")
            raise
        except (ConnectionError, TimeoutError, OSError) as e:
            if tries < 8:
                tries += 1
                time.sleep(min(64, 2 ** tries + random.random()))
                continue
            db.update_video(video_id, status="ready", error=f"upload failed: {e}")
            raise
    yid = response["id"]
    db.update_video(video_id, youtube_id=yid, status="scheduled", error="")
    db.log("info", "youtube", f"{video_id}: uploaded as {yid} ({'scheduled ' + slot if 'publishAt' in status else 'private'})")

    # follow-up calls are best effort: a failure here never re-uploads the video
    # the first comment waits until the video is public (YouTube refuses comments on private videos):
    # sync_status() posts it when it sees the video go public
    for step in (_set_thumbnail, _set_captions, _add_playlist):
        try:
            step(yt, yid, v)
        except Exception as e:
            db.log("warn", "youtube", f"{video_id}: {step.__name__} failed: {e}")
    if not audited:
        title = (v.get("meta") or {}).get("title") or v.get("title") or video_id
        kind = "Short" if v["kind"] == "short" else "Uzun video"
        db.log("action", "youtube", f"Zamanla: \"{title}\" ({kind}) → {config.local_time(slot) if slot else 'hemen'}",
               {"type": "schedule", "youtube_id": yid, "title": title, "kind": kind,
                "when": config.local_time(slot) if slot else "", "slot_at": slot or ""})
    return yid


def _set_thumbnail(yt, yid, v):
    from googleapiclient.http import MediaFileUpload
    thumbs = v["meta"].get("thumbnails") or []
    if not thumbs or v["kind"] != "long":
        return
    choice = v["meta"].get("thumbnail_choice", 0)
    path = thumbs[min(choice, len(thumbs) - 1)]
    _execute(yt.thumbnails().set(videoId=yid, media_body=MediaFileUpload(path)), "thumbnails.set")


def _set_captions(yt, yid, v):
    from googleapiclient.http import MediaFileUpload
    srt = v["meta"].get("srt_path")
    if not srt or not Path(srt).exists():
        return
    body = {"snippet": {"videoId": yid, "language": "en", "name": "English", "isDraft": False}}
    _execute(yt.captions().insert(part="snippet", body=body,
                                  media_body=MediaFileUpload(srt, mimetype="application/octet-stream")), "captions.insert")


def _add_playlist(yt, yid, v):
    names = {p["key"]: p["name"] for p in config.get("content.pillars", [])}
    name = "One-Chart Shorts" if v["kind"] == "short" else names.get(v.get("pillar"), None)
    if not name:
        return
    from googleapiclient.errors import HttpError
    pid = ensure_playlist(name, yt)
    body = {"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": yid}}}
    try:
        _execute(yt.playlistItems().insert(part="snippet", body=body), "playlistItems.insert")
    except HttpError as e:
        if e.resp.status != 409:   # 409 alreadyExists: the video is already in the playlist, which is the goal
            raise


def _first_comment(yt, yid, v):
    """One factual first comment from the channel (the sources / a question), only on a public video."""
    text = (v.get("meta") or {}).get("pinned_comment")
    if not text or not config.get("publishing.post_comment", True) or (v.get("meta") or {}).get("comment_posted"):
        return
    ch = db.get_setting("channel_info") or channel_info(yt)
    body = {"snippet": {"channelId": ch["id"], "videoId": yid,
                        "topLevelComment": {"snippet": {"textOriginal": text}}}}
    _execute(yt.commentThreads().insert(part="snippet", body=body), "commentThreads.insert")
    meta = dict(v.get("meta") or {})
    meta["comment_posted"] = True
    db.update_video(v["id"], meta=meta)
    title = meta.get("title") or v.get("title") or v["id"]
    db.log("action", "youtube", f"İlk yorumu sabitle: \"{title}\"",
           {"type": "pin", "youtube_id": yid, "title": title, "kind": "Short" if v["kind"] == "short" else "Uzun video"})


# ------------------------------------------------------------------ management
def cancel(video_id: str):
    """Un-schedule: make the video private and clear publishAt. Never deletes."""
    v = db.get_video(video_id)
    if v and v.get("youtube_id") and not v["youtube_id"].startswith("DRYRUN"):
        yt = service()
        _execute(yt.videos().update(part="status", body={"id": v["youtube_id"], "status": {
            "privacyStatus": "private", "selfDeclaredMadeForKids": False}}), "videos.update")
    db.update_video(video_id, status="cancelled")
    db.log("info", "youtube", f"{video_id}: cancelled (kept private on YouTube)")


def update_snippet(video_id: str, title: str | None = None, description: str | None = None):
    v = db.get_video(video_id)
    yt = service()
    r = _execute(yt.videos().list(part="snippet", id=v["youtube_id"]), "videos.list")
    sn = r["items"][0]["snippet"]
    if title:
        sn["title"] = title
    if description:
        sn["description"] = description
    _execute(yt.videos().update(part="snippet", body={"id": v["youtube_id"], "snippet": sn}), "videos.update")


def set_thumbnail(video_id: str, index: int):
    v = db.get_video(video_id)
    meta = v["meta"]
    meta["thumbnail_choice"] = index
    db.update_video(video_id, meta=meta)
    _set_thumbnail(service(), v["youtube_id"], db.get_video(video_id))


def sync_status() -> int:
    """Mark scheduled videos as published once YouTube shows them public."""
    rows = [v for v in db.videos("scheduled") if v.get("youtube_id") and not v["youtube_id"].startswith("DRYRUN")]
    if not rows:
        return 0
    yt = service()
    n = 0
    for i in range(0, len(rows), 50):
        chunk = rows[i:i + 50]
        r = _execute(yt.videos().list(part="status,snippet", id=",".join(v["youtube_id"] for v in chunk)), "videos.list")
        by_id = {it["id"]: it for it in r.get("items", [])}
        for v in chunk:
            it = by_id.get(v["youtube_id"])
            _report_stuck(v, it)
            if it and it["status"]["privacyStatus"] == "public":
                db.update_video(v["id"], status="published",
                                published_at=it["snippet"].get("publishedAt", db.now()))
                n += 1
                try:
                    _first_comment(yt, v["youtube_id"], db.get_video(v["id"]))
                except Exception as e:
                    db.log("warn", "youtube", f"{v['id']}: first comment failed: {e}")
    return n


def _report_stuck(v: dict, it: dict | None) -> None:
    """A scheduled video whose slot passed an hour ago but is not public: log why, once per status."""
    from datetime import datetime, timedelta, timezone
    try:
        due = datetime.fromisoformat(v["slot_at"]) + timedelta(hours=1) < datetime.now(timezone.utc)
    except (TypeError, ValueError):
        return
    if not due or (it and it["status"].get("privacyStatus") == "public"):
        return
    st = it["status"] if it else {}
    why = ("YouTube'da bulunamadı (silinmiş ya da kaldırılmış olabilir)" if not it else
           ", ".join(f"{k}={st[k]}" for k in ("privacyStatus", "uploadStatus", "publishAt", "failureReason",
                                                 "rejectionReason") if st.get(k)))
    meta = dict(v.get("meta") or {})
    if meta.get("stuck_status") != why:
        meta["stuck_status"] = why
        db.update_video(v["id"], meta=meta)
        db.log("warn", "youtube", f"{v['id']} ({v['youtube_id']}): yayın saati geçti ama herkese açık değil: {why}")


def fetch_comments(max_threads: int = 100) -> int:
    yt = service()
    ch = db.get_setting("channel_info") or channel_info(yt)
    r = _execute(yt.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=ch["id"],
                                          maxResults=min(100, max_threads), order="time", textFormat="plainText"),
                 "commentThreads.list")
    n = 0
    for it in r.get("items", []):
        top = it["snippet"]["topLevelComment"]["snippet"]
        if top.get("authorChannelId", {}).get("value") == ch["id"]:
            continue
        db.ex("INSERT OR IGNORE INTO comments(comment_id,video_id,author,text,published_at,likes) VALUES(?,?,?,?,?,?)",
              (it["id"], it["snippet"].get("videoId"), top.get("authorDisplayName"), top.get("textDisplay"),
               top.get("publishedAt"), top.get("likeCount", 0)))
        n += 1
    return n


def reply_comment(comment_id: str, text: str):
    yt = service()
    _execute(yt.comments().insert(part="snippet", body={"snippet": {"parentId": comment_id, "textOriginal": text}}),
             "comments.insert")
    db.ex("UPDATE comments SET reply_status='posted', reply_draft=? WHERE comment_id=?", (text, comment_id))

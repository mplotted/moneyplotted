"""SQLite persistence: the project's long-term memory.

Everything the system does is recorded here, so any run (VPS, GitHub Actions, a new
session) can read the current state and continue where the last one stopped.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_path: Path | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS ideas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  topic TEXT NOT NULL,
  pillar TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'long',          -- long | short
  angle TEXT DEFAULT '',
  keywords TEXT DEFAULT '[]',
  est_minutes REAL DEFAULT 10,
  audience TEXT DEFAULT '',
  viral_score INTEGER DEFAULT 50,
  search_score INTEGER DEFAULT 50,
  evergreen INTEGER DEFAULT 1,
  cost_usd REAL DEFAULT 0.5,
  priority REAL DEFAULT 50,
  rationale TEXT DEFAULT '',
  source TEXT DEFAULT 'seed',                  -- seed | llm | competitor | comment | trend | followup | manual
  status TEXT DEFAULT 'new',                   -- new | planned | used | rejected
  fingerprint TEXT UNIQUE,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY,                         -- slug, e.g. 2026-12-14-long-compound-interest
  idea_id INTEGER REFERENCES ideas(id),
  kind TEXT NOT NULL,                          -- long | short
  pillar TEXT,
  title TEXT,
  status TEXT NOT NULL DEFAULT 'planned',      -- planned|scripted|rendered|qc_failed|ready|uploading|scheduled|published|cancelled|failed
  slot_at TEXT,                                -- planned publish time (UTC ISO)
  dir TEXT,                                    -- working directory with all files
  meta TEXT DEFAULT '{}',                      -- titles, description, tags, thumbnails, chapters ...
  qc TEXT DEFAULT '{}',
  youtube_id TEXT UNIQUE,
  published_at TEXT,
  attempts INTEGER DEFAULT 0,
  error TEXT DEFAULT '',
  cost_usd REAL DEFAULT 0,
  parent_id TEXT,                              -- shorts made from a long video
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_id TEXT, stage TEXT NOT NULL, status TEXT NOT NULL,
  started_at TEXT NOT NULL, finished_at TEXT, error TEXT DEFAULT '', detail TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, level TEXT NOT NULL, module TEXT NOT NULL, message TEXT NOT NULL,
  data TEXT DEFAULT '{}', notified INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS costs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, provider TEXT NOT NULL, item TEXT NOT NULL,
  units REAL DEFAULT 0, usd REAL NOT NULL, video_id TEXT
);

CREATE TABLE IF NOT EXISTS api_quota (
  day TEXT NOT NULL, api TEXT NOT NULL, units INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, api)
);

CREATE TABLE IF NOT EXISTS video_metrics (
  video_id TEXT NOT NULL, day TEXT NOT NULL,
  views INTEGER, minutes REAL, avg_view_sec REAL, avg_view_pct REAL,
  impressions INTEGER, ctr REAL, likes INTEGER, comments INTEGER, shares INTEGER,
  subs_gained INTEGER, subs_lost INTEGER,
  PRIMARY KEY (video_id, day)
);

CREATE TABLE IF NOT EXISTS video_retention (
  video_id TEXT NOT NULL, ratio REAL NOT NULL, watch_ratio REAL, rel_perf REAL,
  fetched_at TEXT, PRIMARY KEY (video_id, ratio)
);

CREATE TABLE IF NOT EXISTS channel_daily (
  day TEXT PRIMARY KEY, subs INTEGER, total_views INTEGER, views INTEGER, minutes REAL,
  long_minutes REAL, short_views INTEGER, subs_gained INTEGER, subs_lost INTEGER,
  revenue_usd REAL
);

CREATE TABLE IF NOT EXISTS breakdowns (
  day TEXT NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL, value REAL,
  PRIMARY KEY (day, kind, key)
);

CREATE TABLE IF NOT EXISTS competitors (
  channel_id TEXT PRIMARY KEY, title TEXT, handle TEXT, subs INTEGER, views INTEGER,
  videos INTEGER, prev_subs INTEGER, fetched_at TEXT, notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS competitor_videos (
  video_id TEXT PRIMARY KEY, channel_id TEXT, title TEXT, published_at TEXT,
  views INTEGER, duration_sec INTEGER, outlier REAL, fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS trends (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, topic TEXT NOT NULL,
  why TEXT, fit_score INTEGER, source TEXT, used INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS licenses (
  id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, asset_type TEXT, asset TEXT,
  source TEXT, license TEXT, url TEXT, ts TEXT
);

CREATE TABLE IF NOT EXISTS insights (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL,
  text TEXT NOT NULL, weight REAL DEFAULT 1.0, active INTEGER DEFAULT 1, data TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS experiments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, kind TEXT, before TEXT, after TEXT,
  started_at TEXT, decided_at TEXT, result TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL,
  summary TEXT NOT NULL, data TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS revenue (
  month TEXT NOT NULL, source TEXT NOT NULL, usd REAL NOT NULL, notes TEXT DEFAULT '',
  PRIMARY KEY (month, source)
);

CREATE TABLE IF NOT EXISTS comments (
  comment_id TEXT PRIMARY KEY, video_id TEXT, author TEXT, text TEXT, published_at TEXT,
  likes INTEGER, category TEXT, reply_draft TEXT, reply_status TEXT DEFAULT 'none'
);
"""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init(path: str | Path | None = None) -> sqlite3.Connection:
    global _conn, _path
    with _lock:
        if path is None:
            from .config import data_dir
            path = data_dir() / "state.db"
        path = Path(path)
        if _conn is not None and _path == path:
            return _conn
        path.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
        _conn.executescript(SCHEMA)
        _path = path
        _scrub_existing()
        return _conn


def conn() -> sqlite3.Connection:
    return _conn or init()


@contextmanager
def tx():
    c = conn()
    with _lock:
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise


def q(sql: str, args: Iterable[Any] = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, tuple(args)).fetchall()]


def q1(sql: str, args: Iterable[Any] = ()) -> dict | None:
    rows = q(sql, args)
    return rows[0] if rows else None


# ---------- secret redaction ----------
# Error texts often contain request URLs (Telegram puts the bot token in the URL, Google API errors can
# carry key=...). Nothing that is written to the database or printed may contain a secret.
_SECRET_ENV = ("ANTHROPIC_API_KEY", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN", "YT_API_KEY", "FRED_API_KEY",
               "TELEGRAM_BOT_TOKEN", "ELEVENLABS_API_KEY", "GOOGLE_TTS_API_KEY", "DASHBOARD_PASSWORD",
               "DASHBOARD_SECRET")
_SECRET_RE = [
    (re.compile(r"(bot)\d{5,}:[A-Za-z0-9_-]{20,}"), r"\1***"),
    (re.compile(r"((?:[?&]|\b)(?:key|api_key|access_token|refresh_token|client_secret)=)[^&\s\"'<>]+"), r"\1***"),
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"), "***"),
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "***"),
    (re.compile(r"ya29\.[0-9A-Za-z_.-]{10,}"), "***"),
    (re.compile(r"1//0[0-9A-Za-z_-]{20,}"), "***"),
    (re.compile(r"GOCSPX-[0-9A-Za-z_-]{10,}"), "***"),
]


def redact(text: Any) -> Any:
    if not isinstance(text, str) or not text:
        return text
    for name in _SECRET_ENV:
        v = os.environ.get(name, "")
        if len(v) >= 8 and v in text:
            text = text.replace(v, "***")
    for rx, rep in _SECRET_RE:
        text = rx.sub(rep, text)
    return text


def _scrub_existing():
    """One pass over stored error texts, for rows written before redaction existed."""
    for table, cols in (("events", ("message", "data")), ("jobs", ("error", "detail")), ("videos", ("error",))):
        for col in cols:
            for r in _conn.execute(f"SELECT rowid, {col} FROM {table} WHERE {col} LIKE '%bot%:%' OR {col} LIKE '%key=%' "
                                   f"OR {col} LIKE '%sk-ant-%' OR {col} LIKE '%AIza%' OR {col} LIKE '%ya29.%' "
                                   f"OR {col} LIKE '%1//0%' OR {col} LIKE '%GOCSPX-%' OR {col} LIKE '%token%'").fetchall():
                clean = redact(r[1])
                if clean != r[1]:
                    _conn.execute(f"UPDATE {table} SET {col}=? WHERE rowid=?", (clean, r[0]))


def ex(sql: str, args: Iterable[Any] = ()) -> int:
    with _lock:
        cur = conn().execute(sql, tuple(redact(a) for a in args))
        return cur.lastrowid


# ---------- settings ----------
def get_setting(key: str, default: Any = None) -> Any:
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(r["value"]) if r else default


def set_setting(key: str, value: Any):
    ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
       (key, json.dumps(value)))


# ---------- logging / memory ----------
def log(level: str, module: str, message: str, data: dict | None = None):
    ex("INSERT INTO events(ts,level,module,message,data) VALUES(?,?,?,?,?)",
       (now(), level, module, message, json.dumps(data or {}, default=str)))
    print(f"[{level}] {module}: {redact(message)}", flush=True)


def log_decision(kind: str, summary: str, data: dict | None = None):
    ex("INSERT INTO decisions(ts,kind,summary,data) VALUES(?,?,?,?)",
       (now(), kind, summary, json.dumps(data or {}, default=str)))


# ---------- videos ----------
def get_video(vid: str) -> dict | None:
    r = q1("SELECT * FROM videos WHERE id=?", (vid,))
    if r:
        r["meta"] = json.loads(r["meta"] or "{}")
        r["qc"] = json.loads(r["qc"] or "{}")
    return r


def update_video(vid: str, **fields):
    if "meta" in fields and not isinstance(fields["meta"], str):
        fields["meta"] = json.dumps(fields["meta"], default=str)
    if "qc" in fields and not isinstance(fields["qc"], str):
        fields["qc"] = json.dumps(fields["qc"], default=str)
    fields["updated_at"] = now()
    cols = ", ".join(f"{k}=?" for k in fields)
    ex(f"UPDATE videos SET {cols} WHERE id=?", (*fields.values(), vid))


def videos(status: str | None = None, kind: str | None = None, limit: int = 500) -> list[dict]:
    sql, args = "SELECT * FROM videos WHERE 1=1", []
    if status:
        sql += " AND status=?"; args.append(status)
    if kind:
        sql += " AND kind=?"; args.append(kind)
    sql += " ORDER BY COALESCE(slot_at, created_at) DESC LIMIT ?"
    args.append(limit)
    rows = q(sql, args)
    for r in rows:
        r["meta"] = json.loads(r["meta"] or "{}")
        r["qc"] = json.loads(r["qc"] or "{}")
    return rows

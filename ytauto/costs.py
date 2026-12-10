"""Cost ledger, budget guard and API quota tracking."""
from __future__ import annotations

from datetime import datetime, timezone

from . import config, db

# USD per 1M tokens (input, output). Cache reads 0.1x input, cache writes 1.25x input.
LLM_PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.0, 40.0),
}
WEB_SEARCH_USD = 10.0 / 1000  # per search
ELEVENLABS_USD_PER_1K_CHARS = 0.22  # approx. Creator plan overage; plan fee tracked separately

# YouTube Data API v3 quota units (conservative values)
YT_QUOTA = {
    "videos.insert": 1600, "videos.update": 50, "videos.list": 1, "thumbnails.set": 50,
    "captions.insert": 400, "playlistItems.insert": 50, "playlistItems.list": 1,
    "playlists.list": 1, "playlists.insert": 50, "commentThreads.insert": 50,
    "commentThreads.list": 1, "comments.insert": 50, "channels.list": 1, "search.list": 100,
}
YT_DAILY_QUOTA = 10000


class BudgetExceeded(RuntimeError):
    pass


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def spent(period: str = "day") -> float:
    prefix = _today() if period == "day" else _today()[:7]
    r = db.q1("SELECT COALESCE(SUM(usd),0) s FROM costs WHERE substr(ts,1,?)=?", (len(prefix), prefix))
    return float(r["s"]) if r else 0.0


def guard(estimated_usd: float, what: str):
    """Raise BudgetExceeded if this paid call would cross the daily or monthly budget."""
    if estimated_usd <= 0:
        return
    daily, monthly = config.get("budget.daily_usd", 3.0), config.get("budget.monthly_usd", 40.0)
    hard = config.get("budget.hard_stop", True)
    d, m = spent("day"), spent("month")
    if d + estimated_usd > daily or m + estimated_usd > monthly:
        msg = (f"Budget limit: {what} (~${estimated_usd:.2f}) blocked. "
               f"Today ${d:.2f}/{daily}, month ${m:.2f}/{monthly}")
        db.log("warn", "costs", msg)
        if hard:
            raise BudgetExceeded(msg)


def record(provider: str, item: str, usd: float, units: float = 0, video_id: str | None = None):
    db.ex("INSERT INTO costs(ts,provider,item,units,usd,video_id) VALUES(?,?,?,?,?,?)",
          (db.now(), provider, item, units, usd, video_id))
    if video_id:
        db.ex("UPDATE videos SET cost_usd = cost_usd + ? WHERE id=?", (usd, video_id))


def llm_cost(model: str, usage) -> float:
    pin, pout = LLM_PRICES.get(model, LLM_PRICES["claude-opus-5-5"])
    inp = getattr(usage, "input_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    cr = getattr(usage, "cache_read_input_tokens", 0) or 0
    cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
    usd = (inp * pin + out * pout + cr * pin * 0.1 + cw * pin * 1.25) / 1e6
    stu = getattr(usage, "server_tool_use", None)
    searches = getattr(stu, "web_search_requests", 0) if stu else 0
    return usd + (searches or 0) * WEB_SEARCH_USD


# ---------- YouTube quota ----------
def _quota_day() -> str:
    """Google resets YouTube API quota at midnight Pacific Time, so the ledger uses that day."""
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def quota_used(api: str = "youtube") -> int:
    r = db.q1("SELECT units FROM api_quota WHERE day=? AND api=?", (_quota_day(), api))
    return int(r["units"]) if r else 0


def quota_take(method: str, api: str = "youtube", n: int = 1):
    units = YT_QUOTA.get(method, 1) * n
    if quota_used(api) + units > YT_DAILY_QUOTA:
        raise BudgetExceeded(f"YouTube API daily quota would be exceeded by {method}")
    db.ex("INSERT INTO api_quota(day,api,units) VALUES(?,?,?) "
          "ON CONFLICT(day,api) DO UPDATE SET units=units+excluded.units", (_quota_day(), api, units))

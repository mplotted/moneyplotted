"""Trend radar. Three free or cheap signals:

1. New official data releases (FRED: CPI, mortgage rates, unemployment, home prices, savings rate).
   A fresh data point = a timely "Economy, Plotted" short or a long-video update. Free (FRED key).
2. YouTube "most popular" chart for Education in US/GB filtered by money keywords (1 quota unit each).
3. Weekly web scan by the LLM with server-side web search (~$0.30), scored for chart-ability.

No unofficial scraping, no Google Trends scraping libraries.
"""
from __future__ import annotations

import re

from .. import config, db, llm

WATCH_SERIES = {
    "CPIAUCSL": ("US inflation (CPI)", "yoy"),
    "MORTGAGE30US": ("30-year mortgage rate", None),
    "UNRATE": ("US unemployment rate", None),
    "CSUSHPINSA": ("US home prices (Case-Shiller)", "yoy"),
    "PSAVERT": ("US personal saving rate", None),
    "FEDFUNDS": ("Fed funds rate", None),
}
MONEY_WORDS = re.compile(r"\b(money|salary|rent|mortgage|house|housing|inflation|tax|debt|loan|invest|stock|401k|"
                         r"retire|budget|price|cost|wage|economy|recession|bank|credit|savings?)\b", re.I)


def _add_trend(topic: str, why: str, fit: int, source: str) -> bool:
    if db.q1("SELECT 1 FROM trends WHERE topic=? AND ts>datetime('now','-30 day')", (topic,)):
        return False
    db.ex("INSERT INTO trends(ts,topic,why,fit_score,source) VALUES(?,?,?,?,?)", (db.now(), topic, why, fit, source))
    return True


def data_releases() -> int:
    if not config.secret("FRED_API_KEY"):
        return 0
    from ..production.data import fred
    seen = db.get_setting("fred_last_obs", {})
    n = 0
    for sid, (name, tr) in WATCH_SERIES.items():
        try:
            pts = fred(sid, start="2023-01-01", transform=tr)
        except Exception as e:
            db.log("warn", "trends", f"FRED {sid}: {e}")
            continue
        if not pts:
            continue
        last = pts[-1]
        if seen.get(sid) != last[0]:
            if sid in seen:  # first run only records the baseline
                prev = pts[-2][1] if len(pts) > 1 else None
                change = f" (previous {prev:.2f})" if prev is not None else ""
                unit = "% y/y" if tr == "yoy" else ""
                if _add_trend(f"New data: {name} {last[1]:.2f}{unit}", f"Fresh FRED release for {sid}{change}", 80, "fred"):
                    n += 1
            seen[sid] = last[0]
    db.set_setting("fred_last_obs", seen)
    return n


def youtube_popular() -> int:
    from .competitors import _exec, _service
    yt = _service()
    n = 0
    for region in ("US", "GB"):
        try:
            r = _exec(yt.videos().list(part="snippet,statistics", chart="mostPopular", regionCode=region,
                                       videoCategoryId="27", maxResults=50), "videos.list")
        except Exception as e:
            db.log("warn", "trends", f"mostPopular {region}: {e}")
            continue
        for it in r.get("items", []):
            t = it["snippet"]["title"]
            if MONEY_WORDS.search(t):
                views = int(it["statistics"].get("viewCount", 0))
                if _add_trend(t[:140], f"Trending in Education ({region}), {views:,} views", 55, "youtube"):
                    n += 1
    return n


SCAN_SCHEMA = {
    "type": "object",
    "properties": {"topics": {"type": "array", "items": {
        "type": "object",
        "properties": {"topic": {"type": "string"}, "why": {"type": "string"},
                       "fit_score": {"type": "integer"}, "data_angle": {"type": "string"},
                       "video_title": {"type": "string"}, "pillar": {"type": "string"}},
        "required": ["topic", "why", "fit_score", "data_angle", "video_title", "pillar"],
        "additionalProperties": False}}},
    "required": ["topics"], "additionalProperties": False,
}


def llm_scan() -> int:
    if not llm.available():
        return 0
    pillars = ", ".join(p["key"] for p in config.get("content.pillars", []))
    system = ("You scout timely personal-finance and economics topics for a data-driven YouTube channel "
              "(US/UK/CA/AU audience). Only report what you actually found in this week's sources. "
              "fit_score (0-100) = how well the topic can be explained with public data and charts AND how "
              "long it stays relevant. Never invent numbers.")
    prompt = (f"Search the web for the personal-finance and economy stories people are discussing this week "
              f"(prices, housing, wages, rates, taxes, retirement, debt). Return up to 8 topics. "
              f"pillar must be one of: {pillars}. video_title must be honest (no clickbait).")
    res = llm.generate_json(system, prompt, SCAN_SCHEMA, web_search=True, max_searches=6, effort="medium",
                            est_usd=0.4, purpose="trend-scan")
    from . import ideas
    n = 0
    for t in res.get("topics", []):
        if _add_trend(t["topic"][:140], f"{t['why']} | angle: {t['data_angle']}", int(t["fit_score"]), "web"):
            n += 1
        if int(t["fit_score"]) >= 75:
            ideas.add({"title": t["video_title"], "topic": t["topic"], "pillar": t["pillar"], "kind": "long",
                       "angle": t["data_angle"], "viral_score": 65, "search_score": 55, "evergreen": False,
                       "rationale": t["why"], "cost_usd": 0.6}, "trend")
    return n


def refresh(weekly_scan: bool = False) -> dict:
    out = {}
    for name, fn in (("fred", data_releases), ("youtube", youtube_popular)):
        try:
            out[name] = fn()
        except Exception as e:
            db.log("warn", "trends", f"{name}: {e}")
    if weekly_scan:
        try:
            out["web"] = llm_scan()
        except Exception as e:
            db.log("warn", "trends", f"web scan: {e}")
    return out

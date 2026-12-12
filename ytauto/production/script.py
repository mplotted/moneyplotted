"""Script generation, validation, repair and fact-checking with Claude.

Flow:  idea -> write_script() -> validate() -> (repair) -> fact_check() -> (repair) -> script JSON
The model must put every non-calculated number behind a cited source; chart numbers that can be
computed are emitted as `data` blocks and calculated by code (production/data.py).
"""
from __future__ import annotations

import json
import re

from .. import config, db, llm
from .scenes import SCENE_TYPES

SCENE_FIELDS = {
    "title": "text (<=14 words), highlight (list of words to color), subtitle (optional)",
    "big_number": "value (number), unit ('$','%','x','' or a suffix like ' yrs'), from (optional), decimals (optional), label, sublabel, color (amber|mint|coral)",
    "line_chart": "series [{name, points [[x,y],...], color_hex optional}] OR data blocks; unit; x_label; x_unit; annotations [{x, text}] (<=3); gap {between:[i,j]} optional; y_min optional",
    "bar_compare": "bars [{label, value, color_hex optional}] (2-8) OR data blocks; unit; highlight (index) optional; decimals optional",
    "versus": "left {title, value, unit, note, color}, right {...}, verdict",
    "bullets": "items [str] (2-4, each <= 9 words)",
    "unit_grid": "highlight (0-100 = how many in 100), label, sublabel, color",
    "formula": "lines [str] (1-3), result (str)",
    "timeline": "events [{label, text}] (3-6)",
    "quote": "text, attribution",
    "donut": "segments [{label, value, color_hex optional}] (2-5), center_label",
    "end_card": "next_title, cta (optional)",
}

DATA_BLOCKS = """Data blocks (preferred over typing numbers yourself whenever the number is a calculation):
  {"calc":"fv_series","monthly":200,"rate":0.07,"start_age":25,"end_age":65,"from_age":25,"stop_age":35,"name":"..."}  -> line series of balance by age
  {"calc":"fv","monthly":200,"rate":0.07,"years":40}        -> single value
  {"calc":"monthly_needed","target":1000000,"rate":0.07,"years":30,"name":"..."} -> value or bar
  {"calc":"loan_payment","principal":300000,"rate":0.065,"years":30,"name":"..."}
  {"calc":"real_value","amount":100,"inflation":0.03,"years":20}
  {"calc":"rule_of_72","rate_pct":7}
  {"fred":"SERIES_ID","start":"1990-01-01","freq":"a","transform":"yoy","name":"..."} -> official FRED time series
  {"worldbank":"INDICATOR","country":"US","start":1990,"end":2024,"name":"..."}       -> World Bank series
Put them in visual_json as "data": [ ... ]. Rates are decimals (0.07 = 7%)."""

SYSTEM = f"""You are the head writer of "Money, Plotted", an English-language YouTube channel that explains
personal finance and everyday economics with real data and animated charts. Slogan: "Every claim, a chart.
Every chart, a source." Audience: 22-40 year olds in the US, UK, Canada and Australia who want to make
better money decisions without hype.

VOICE: calm, clear, warm, slightly witty; like a smart friend doing the math with you. Short sentences.
Concrete numbers. No hype, no fear-mongering, no get-rich promises, no "smash that like button".
Narration is read by a synthetic voice: write numbers with digits and symbols ($200, 7%, 2025), avoid
abbreviations it could misread, avoid parentheses, keep sentences under 30 words.

STRUCTURE (long videos, 8-12 minutes, 1,250-1,700 words of narration):
1. Hook in the first 2 sentences: the surprising result or question, stated plainly. No channel intro.
2. Promise: what the viewer will understand by the end.
3. 3-6 chapters; each answers a sub-question with a chart. Re-hook at each chapter start.
4. A practical "what this means for you" section.
5. End card scene that points to a related video naturally. Last line: "Not financial advice, just the math."

SHORTS (35-50 seconds, 80-115 words): 3-5 scenes, first sentence is the hook, one idea, one chart,
a clear payoff, and a final line that makes viewers want the long video. No "subscribe" begging.

SCENES: Each scene is one visual + its narration (1-5 sentences). Allowed types and their visual_json fields:
{json.dumps(SCENE_FIELDS, indent=1)}
{DATA_BLOCKS}
Use variety: never more than 2 scenes of the same type in a row; at least 4 different chart types in a
long video. Every scene showing a number needs "source" (short text shown on screen) unless it is a
calculation, then source = "Money, Plotted calculation: <assumptions>". Add "chapter" (2-4 words) on the
first scene of each chapter; at least 3 chapters in a long video.

ACCURACY RULES (critical, the channel lives on trust):
- Every factual number that is not a calculation must come from a reputable source you list in "sources"
  (government statistics, central banks, peer-reviewed or well-known research, major institutions) and be
  listed in "claims" with its source_id. Use web search to confirm figures and get the latest values.
- Never invent statistics, quotes or studies. If unsure, frame it as an assumption and say so.
- State assumptions on screen and in narration (rate of return, inflation, time period).
- Not financial advice: educate, do not tell individuals what to buy. No specific stock picks.
- Titles and thumbnails must be accurate to the content (curiosity yes, deception no).

OUTPUT: JSON matching the schema. visual_json is a JSON-encoded string with the type-specific fields."""

SCENE_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": SCENE_TYPES},
        "narration": {"type": "string"},
        "kicker": {"type": "string"},
        "title": {"type": "string"},
        "chapter": {"type": "string"},
        "source": {"type": "string"},
        "visual_json": {"type": "string"},
    },
    "required": ["type", "narration", "kicker", "title", "chapter", "source", "visual_json"],
    "additionalProperties": False,
}

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "title_options": {"type": "array", "items": {"type": "string"}},
        "chosen_title": {"type": "string"},
        "headline": {"type": "string"},
        "hook": {"type": "string"},
        "description_intro": {"type": "string"},
        "thumbnail_variants": {"type": "array", "items": {
            "type": "object",
            "properties": {"style": {"type": "string", "enum": ["big_number", "chart", "versus"]},
                           "text": {"type": "string"}, "number": {"type": "string"},
                           "subtext": {"type": "string"}, "left": {"type": "string"}, "right": {"type": "string"}},
            "required": ["style", "text", "number", "subtext", "left", "right"], "additionalProperties": False}},
        "tags": {"type": "array", "items": {"type": "string"}},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "pinned_comment": {"type": "string"},
        "sources": {"type": "array", "items": {
            "type": "object", "properties": {"id": {"type": "string"}, "name": {"type": "string"}, "url": {"type": "string"}},
            "required": ["id", "name", "url"], "additionalProperties": False}},
        "claims": {"type": "array", "items": {
            "type": "object", "properties": {"claim": {"type": "string"}, "source_id": {"type": "string"},
                                             "verified": {"type": "boolean"}},
            "required": ["claim", "source_id", "verified"], "additionalProperties": False}},
        "end_screen_next": {"type": "string"},
        "scenes": {"type": "array", "items": SCENE_SCHEMA},
    },
    "required": ["title_options", "chosen_title", "headline", "hook", "description_intro", "thumbnail_variants",
                 "tags", "hashtags", "pinned_comment", "sources", "claims", "end_screen_next", "scenes"],
    "additionalProperties": False,
}

FACTCHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {"type": "array", "items": {
            "type": "object",
            "properties": {"claim": {"type": "string"}, "status": {"type": "string", "enum": ["verified", "unverified", "wrong"]},
                           "correction": {"type": "string"}, "evidence_url": {"type": "string"}},
            "required": ["claim", "status", "correction", "evidence_url"], "additionalProperties": False}},
        "overall_ok": {"type": "boolean"},
        "notes": {"type": "string"},
    },
    "required": ["items", "overall_ok", "notes"],
    "additionalProperties": False,
}


def _insights_text() -> str:
    rows = db.q("SELECT text FROM insights WHERE active=1 ORDER BY weight DESC, id DESC LIMIT 12")
    return "\n".join(f"- {r['text']}" for r in rows) or "- (no performance data yet)"


def _recent_titles() -> str:
    rows = db.q("SELECT title FROM videos WHERE title IS NOT NULL ORDER BY created_at DESC LIMIT 40")
    return "\n".join(f"- {r['title']}" for r in rows) or "- (none yet)"


def write_script(idea: dict, kind: str = "long", next_title: str = "", video_id: str | None = None) -> dict:
    lo, hi = config.get("content.long_target_minutes", [8, 12]) if kind == "long" else (0, 1)
    target = (f"LONG video, {lo}-{hi} minutes, 1,250-1,700 words, 14-24 scenes" if kind == "long" else
              "SHORT (vertical), 35-50 seconds, 80-115 words (the voice reads about 135 words a minute; over 125 words runs past 55 s and fails QC), 3-5 scenes; headline <= 60 characters")
    prompt = f"""Write a complete production script.

FORMAT: {target}
IDEA: {json.dumps({k: idea.get(k) for k in ('title', 'topic', 'angle', 'pillar', 'keywords', 'audience')}, ensure_ascii=False)}
RELATED VIDEO TO POINT TO AT THE END: {next_title or '(choose a natural follow-up topic)'}

LESSONS LEARNED FROM OUR CHANNEL'S ANALYTICS (apply them):
{_insights_text()}

RECENT TITLES (do not repeat angles or phrasing):
{_recent_titles()}

Requirements: 5 title options (<= 70 chars, accurate, curiosity-driven, the main keyword early),
3 thumbnail variants (one of each style; <= 4 words of text; number field for big_number/chart;
left/right for versus), 10-15 tags, 3 hashtags, a pinned comment that invites a specific answer,
description_intro (2-3 sentences, keyword-rich, no hype). Research current figures with web search."""
    data = llm.generate_json(SYSTEM, prompt, SCRIPT_SCHEMA, web_search=True, max_searches=10,
                             est_usd=1.2 if kind == "long" else 0.3, video_id=video_id,
                             purpose=f"script:{kind}")
    script = _expand(data, kind)
    problems = validate(script, kind)
    if problems:
        script = repair(script, problems, kind, video_id)
    return script


def _expand(data: dict, kind: str) -> dict:
    scenes = []
    for sc in data.get("scenes", []):
        try:
            vis = json.loads(sc.get("visual_json") or "{}")
        except json.JSONDecodeError:
            vis = {"_invalid_visual_json": sc.get("visual_json")}
        merged = {k: v for k, v in sc.items() if k != "visual_json" and v != ""}
        merged.update(vis)
        scenes.append(merged)
    out = {k: v for k, v in data.items() if k != "scenes"}
    out["scenes"] = scenes
    out["kind"] = kind
    return out


def _collapse(script: dict) -> dict:
    """Back to schema shape (visual_json strings) for repair calls."""
    base = {"type", "narration", "kicker", "title", "chapter", "source"}
    data = {k: v for k, v in script.items() if k not in ("scenes", "kind", "id", "pillar")}
    data.setdefault("description_intro", "")
    data["scenes"] = [{**{k: sc.get(k, "") for k in base},
                       "visual_json": json.dumps({k: v for k, v in sc.items() if k not in base})}
                      for sc in script["scenes"]]
    return data


REQUIRED = {
    "big_number": ["label"], "line_chart": [], "bar_compare": [], "versus": ["left", "right"],
    "bullets": ["items"], "unit_grid": ["highlight", "label"], "formula": ["lines"], "timeline": ["events"],
    "quote": ["text"], "donut": [], "end_card": [], "title": ["text"],
}


def validate(script: dict, kind: str) -> list[str]:
    p = []
    scenes = script.get("scenes", [])
    words = sum(len(s.get("narration", "").split()) for s in scenes)
    if kind == "long":
        if not (1100 <= words <= 1900):
            p.append(f"narration has {words} words; target 1,250-1,700")
        if len(scenes) < 12:
            p.append(f"only {len(scenes)} scenes; need 14-24")
        if len({s.get('chapter') for s in scenes if s.get('chapter')}) < 3:
            p.append("fewer than 3 chapters")
        if scenes and scenes[-1].get("type") != "end_card":
            p.append("last scene must be end_card")
        if len({s.get('type') for s in scenes}) < 5:
            p.append("not enough visual variety (need >= 5 scene types)")
    else:
        if not (70 <= words <= 125):   # the voice reads ~135 words/min; more than 125 words passes 55 s
            p.append(f"short narration has {words} words; target 80-115")
        if not (3 <= len(scenes) <= 6):
            p.append("short needs 3-5 scenes")
        if len(script.get("headline", "")) > 70:
            p.append("headline longer than 70 characters")
    for i in range(2, len(scenes)):
        if scenes[i]["type"] == scenes[i - 1]["type"] == scenes[i - 2]["type"]:
            p.append(f"scenes {i - 2}-{i}: three '{scenes[i]['type']}' scenes in a row")
    src_ids = {s["id"] for s in script.get("sources", [])}
    for c in script.get("claims", []):
        if c.get("source_id") not in src_ids:
            p.append(f"claim '{c.get('claim', '')[:60]}' cites unknown source {c.get('source_id')}")
    for i, s in enumerate(scenes):
        t = s.get("type")
        if t not in SCENE_TYPES:
            p.append(f"scene {i}: unknown type {t}")
            continue
        if "_invalid_visual_json" in s:
            p.append(f"scene {i}: visual_json is not valid JSON")
        for f in REQUIRED.get(t, []):
            if f not in s:
                p.append(f"scene {i} ({t}): missing field {f}")
        if t == "line_chart" and not (s.get("series") or s.get("data")):
            p.append(f"scene {i}: line_chart needs series or data")
        if t == "bar_compare" and not (s.get("bars") or s.get("data")):
            p.append(f"scene {i}: bar_compare needs bars or data")
        if t == "donut" and not s.get("segments"):
            p.append(f"scene {i}: donut needs segments")
        if t == "big_number" and "value" not in s and not s.get("data"):
            p.append(f"scene {i}: big_number needs value")
        if t in ("line_chart", "bar_compare", "big_number", "donut", "unit_grid") and not s.get("source"):
            p.append(f"scene {i} ({t}): number shown without on-screen source")
        if not s.get("narration", "").strip():
            p.append(f"scene {i}: empty narration")
    text = " ".join([script.get("chosen_title", "")] + [s.get("narration", "") for s in scenes]).lower()
    for b in config.get("content.banned_phrases", []):
        if b.lower() in text:
            p.append(f"banned phrase used: '{b}'")
    if len(script.get("chosen_title", "")) > 100:
        p.append("title longer than 100 characters (YouTube limit)")
    return p


def repair(script: dict, problems: list[str], kind: str, video_id: str | None) -> dict:
    db.log("warn", "script", f"{video_id}: repairing script ({len(problems)} problems)", {"problems": problems})
    prompt = ("Fix this script so that every problem below is resolved. Keep what works, keep the facts "
              "and sources accurate, and return the full corrected script.\n\nPROBLEMS:\n- " + "\n- ".join(problems) +
              "\n\nSCRIPT JSON:\n" + json.dumps(_collapse(script), ensure_ascii=False))
    data = llm.generate_json(SYSTEM, prompt, SCRIPT_SCHEMA, est_usd=0.8, video_id=video_id, purpose=f"repair:{kind}")
    fixed = _expand(data, kind)
    remaining = validate(fixed, kind)
    if remaining:
        db.log("warn", "script", f"{video_id}: {len(remaining)} problems remain after repair", {"problems": remaining})
        fixed["_validation_problems"] = remaining
    return fixed


def fact_check(script: dict, video_id: str | None = None, _round: int = 0, save=None) -> dict:
    """Independent second pass with web search over every factual sentence.
    If claims are wrong, the script is repaired and then checked again (once), so the stored
    result always describes the script that will be rendered. `save(script)` keeps the repaired
    script on disk before the second check, so a budget pause never throws paid work away.
    Problems found before a pause are saved as `_pending_problems` and repaired on resume, so a
    second, different check can never wave through an error the first one found."""
    pending = script.pop("_pending_problems", None)
    if pending and _round == 0:
        kind = script.get("kind", "long")
        script = repair(script, pending, kind, video_id)
        script["kind"] = kind
        if save:
            save(dict(script, _pending_factcheck=True))
        return fact_check(script, video_id, _round=1)
    narration = "\n".join(f"[{i}] {s.get('narration', '')}" for i, s in enumerate(script["scenes"]))
    prompt = f"""You are a strict fact-checker for a finance education channel. Check every factual claim in this
narration and these on-screen sources. Calculations based on clearly stated assumptions are fine (mark verified
if the arithmetic is plausible). Statistics, dates, quotes and attributions must be confirmed with web search
from reputable sources. Mark "wrong" only with evidence, and give the exact correction.

SOURCES LISTED: {json.dumps(script.get('sources', []), ensure_ascii=False)}
CLAIMS LISTED: {json.dumps(script.get('claims', []), ensure_ascii=False)}
NARRATION:
{narration}"""
    sys = "You verify facts with web search and report precisely. Be concise."
    res = llm.generate_json(sys, prompt, FACTCHECK_SCHEMA, web_search=True, max_searches=12, est_usd=0.6,
                            video_id=video_id, purpose="factcheck")
    wrong = [i for i in res["items"] if i["status"] == "wrong"]
    history = script.get("_factcheck_history", [])
    script["_factcheck"] = res
    if wrong and _round == 0:
        problems = [f"FACT ERROR: '{w['claim']}' -> correction: {w['correction']} ({w['evidence_url']})" for w in wrong]
        kind = script.get("kind", "long")
        if save:   # if the repair is paused by the budget, the resume repairs exactly these problems
            save(dict(script, _pending_factcheck=True, _pending_problems=problems))
        script = repair(script, problems, kind, video_id)
        script["kind"] = kind
        script["_factcheck_history"] = history + [res]
        if save:
            save(dict(script, _pending_factcheck=True))
        return fact_check(script, video_id, _round=1)
    script.pop("_pending_factcheck", None)
    return script


def build_description(script: dict, chapters: list[tuple[str, str]]) -> str:
    cfg = config.load()["channel"]
    parts = [script.get("description_intro") or script.get("hook", "")]
    if chapters:
        parts.append("Chapters:\n" + "\n".join(f"{t} {title}" for t, title in chapters))
    srcs = [f"[{s['id']}] {s['name']}" + (f" {s['url']}" if s.get("url") else "") for s in script.get("sources", [])]
    if srcs:
        parts.append("Sources & assumptions:\n" + "\n".join(srcs))
    parts.append(f"{cfg['disclaimer']} {cfg['ai_disclosure']}")
    parts.append("Got a money question? Comment it and we may run the numbers in a future episode.")
    parts.append(" ".join(script.get("hashtags", [])[:3]))
    desc = "\n\n".join(p for p in parts if p)
    desc = re.sub(r"[<>]", "", desc)  # YouTube rejects angle brackets
    return desc[:4900]


def derive_short(long_script: dict, index: int, video_id: str | None = None, taken: list[str] | None = None) -> dict:
    """Cut a vertical Short from an already fact-checked long script (no new facts => no new web research).
    Cheap: one call without web search. Each Short ends by pointing to the full video."""
    taken = taken or []
    prompt = f"""Turn ONE insight from this fact-checked long video into a standalone SHORT (vertical),
35-50 seconds, 80-115 words (the voice reads about 135 words a minute; over 125 words runs past 55 s and fails QC), 3-5 scenes, headline <= 60 characters.
Use ONLY facts, numbers and sources that appear in the long script below; do not add new facts.
This is Short #{index + 1}. Pick a different insight from these already used: {json.dumps(taken)}.
Open with the surprising number in the first sentence. The last sentence points to the full video
("Full breakdown on the channel."). Scenes must be simple: big_number, versus, bar_compare, line_chart or donut.

LONG SCRIPT JSON:
{json.dumps(_collapse(long_script), ensure_ascii=False)}"""
    data = llm.generate_json(SYSTEM, prompt, SCRIPT_SCHEMA, effort="medium", est_usd=0.15, video_id=video_id,
                             purpose="script:short-derived")
    script = _expand(data, "short")
    problems = validate(script, "short")
    if problems:
        script = repair(script, problems, "short", video_id)
    script["claims"] = long_script.get("claims", [])
    script["sources"] = script.get("sources") or long_script.get("sources", [])
    if long_script.get("_factcheck"):
        script["_factcheck"] = {"items": [], "inherited_from_parent": True}
    return script

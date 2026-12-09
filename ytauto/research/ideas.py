"""Idea pool: seed import, LLM generation, follow-ups for winners, priority scoring, de-duplication.

Every idea gets a fingerprint (normalised keyword set) so the same topic is never produced twice,
even when the wording differs slightly.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .. import config, db, llm

STOP = set("""a an the of to in on for and or vs versus is are was were be your you my our how why what when
which who whom that this these those it its with without from by at as into than then do does did
really actually explained plotted chart charts data numbers math truth real""".split())


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9$%]+", text.lower())
    out = []
    for w in words:
        if w in STOP or len(w) < 2:
            continue
        if w.endswith("s") and len(w) > 4 and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def fingerprint(title: str, kind: str = "long") -> str:
    toks = sorted(set(_tokens(title)))
    return hashlib.sha1((kind + "|" + " ".join(toks)).encode()).hexdigest()[:16]


def _jaccard(a: str, b: str) -> float:
    x, y = set(_tokens(a)), set(_tokens(b))
    return len(x & y) / max(1, len(x | y))


def pillar_weights() -> dict[str, float]:
    return {p["key"]: float(p.get("weight", 1.0)) for p in config.get("content.pillars", []) if p.get("active", True)}


def priority(idea: dict) -> float:
    """0-100+. Demand signals (search + viral) dominate; evergreen topics and cheap production add a bonus;
    the learned pillar weight multiplies the result."""
    w = pillar_weights().get(idea.get("pillar"), 0.0)
    base = 0.4 * float(idea.get("search_score", 50)) + 0.4 * float(idea.get("viral_score", 50))
    base += 12 if idea.get("evergreen", 1) else 4
    base -= min(10, 4 * float(idea.get("cost_usd", 0.5)))
    bonus = {"followup": 8, "comment": 6, "trend": 5, "competitor": 3}.get(idea.get("source", ""), 0)
    return round((base + bonus) * w, 2)


def add(idea: dict, source: str = "llm") -> int | None:
    """Insert an idea unless a near-duplicate exists. Returns the new id or None."""
    kind = idea.get("kind", "long")
    title = idea["title"].strip()
    fp = fingerprint(title, kind)
    if db.q1("SELECT id FROM ideas WHERE fingerprint=?", (fp,)):
        return None
    for row in db.q("SELECT title FROM ideas WHERE kind=? AND status!='rejected'", (kind,)):
        if _jaccard(row["title"], title) > 0.7:
            return None
    for row in db.q("SELECT title FROM videos WHERE kind=?", (kind,)):
        if row["title"] and _jaccard(row["title"], title) > 0.7:
            return None
    if idea.get("pillar") not in pillar_weights():
        idea["pillar"] = "math_of"
    idea.setdefault("source", source)
    rec = {
        "title": title, "topic": idea.get("topic", title), "pillar": idea["pillar"], "kind": kind,
        "angle": idea.get("angle", ""), "keywords": json.dumps(idea.get("keywords", [])),
        "est_minutes": idea.get("est_minutes", 10 if kind == "long" else 0.75), "audience": idea.get("audience", ""),
        "viral_score": int(idea.get("viral_score", 50)), "search_score": int(idea.get("search_score", 50)),
        "evergreen": 1 if idea.get("evergreen", True) else 0, "cost_usd": float(idea.get("cost_usd", 0.6)),
        "rationale": idea.get("rationale", ""), "source": idea["source"], "status": "new",
        "fingerprint": fp, "created_at": db.now(),
    }
    rec["priority"] = priority(rec)
    cols = ",".join(rec)
    return db.ex(f"INSERT INTO ideas({cols}) VALUES({','.join('?' * len(rec))})", list(rec.values()))


def import_seed(path: str | Path | None = None) -> int:
    path = Path(path or Path(__file__).resolve().parents[2] / "data" / "ideas_seed.json")
    if not path.exists():
        return 0
    n = 0
    for it in json.loads(path.read_text()):
        if add(it, it.get("source", "seed")):
            n += 1
    db.log("info", "ideas", f"seed import: {n} new ideas")
    return n


def recompute_priorities():
    for row in db.q("SELECT * FROM ideas WHERE status='new'"):
        db.ex("UPDATE ideas SET priority=? WHERE id=?", (priority(row), row["id"]))


def pool_size(kind: str = "long") -> int:
    return db.q1("SELECT COUNT(*) n FROM ideas WHERE status='new' AND kind=?", (kind,))["n"]


def pick(kind: str = "long", avoid_pillars: list[str] | None = None) -> dict | None:
    """Highest-priority unused idea, rotating pillars so the channel never repeats one format 3x in a row."""
    avoid = set(avoid_pillars or [])
    rows = db.q("SELECT * FROM ideas WHERE status='new' AND kind=? ORDER BY priority DESC, id LIMIT 50", (kind,))
    for r in rows:
        if r["pillar"] not in avoid:
            return r
    return rows[0] if rows else None


def mark(idea_id: int, status: str):
    db.ex("UPDATE ideas SET status=? WHERE id=?", (status, idea_id))


# ------------------------------------------------------------------ LLM generation
IDEA_SCHEMA = {
    "type": "object",
    "properties": {"ideas": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "title": {"type": "string"}, "topic": {"type": "string"},
            "pillar": {"type": "string"}, "kind": {"type": "string", "enum": ["long", "short"]},
            "angle": {"type": "string"}, "keywords": {"type": "array", "items": {"type": "string"}},
            "audience": {"type": "string"}, "viral_score": {"type": "integer"},
            "search_score": {"type": "integer"}, "evergreen": {"type": "boolean"},
            "data_sources": {"type": "array", "items": {"type": "string"}},
            "rationale": {"type": "string"},
        },
        "required": ["title", "topic", "pillar", "kind", "angle", "keywords", "audience", "viral_score",
                     "search_score", "evergreen", "data_sources", "rationale"],
        "additionalProperties": False}}},
    "required": ["ideas"], "additionalProperties": False,
}

SYSTEM = """You are the head of content for "Money, Plotted", a faceless English-language YouTube channel
that explains personal finance and everyday economics with real data and animated charts.
Audience: 22-45 year-olds in the US, UK, Canada and Australia who want to understand money decisions.
Every video is built from verifiable public data (FRED, BLS, Census, World Bank, OECD, central banks)
or transparent calculations, and every claim on screen has a source.

Rules for ideas:
- The title must be honest: the video must actually deliver what the title promises. No fake urgency,
  no "they don't want you to know", no guaranteed returns, no get-rich-quick, no stock picks.
- Prefer questions people really search for or argue about (rent vs buy, 401k match, car costs,
  inflation, salary by job, fees, debt payoff, retirement math, housing affordability).
- Each idea must be answerable with charts: time series, comparisons, distributions, calculators.
- Scores are your honest 0-100 estimates (they are estimates, not measured data):
  search_score = evergreen search demand; viral_score = how shareable/surprising the chart is.
- pillar must be one of the keys given. kind is "long" (8-12 min) or "short" (<60 s, one chart, one insight).
- Titles under 70 characters. No ALL CAPS words except acronyms, at most one number.
"""


def _context(limit_titles: int = 120) -> str:
    pillars = config.get("content.pillars", [])
    used = [r["title"] for r in db.q("SELECT title FROM ideas ORDER BY id DESC LIMIT ?", (limit_titles,))]
    insights = [r["text"] for r in db.q("SELECT text FROM insights WHERE active=1 ORDER BY weight DESC, id DESC LIMIT 12")]
    outliers = db.q("SELECT cv.title, cv.outlier, c.title ch FROM competitor_videos cv JOIN competitors c "
                    "ON c.channel_id=cv.channel_id WHERE cv.outlier>=2 ORDER BY cv.published_at DESC LIMIT 15")
    trends = db.q("SELECT topic, why FROM trends WHERE used=0 AND fit_score>=60 ORDER BY id DESC LIMIT 10")
    questions = db.q("SELECT text FROM comments WHERE category='question' ORDER BY likes DESC LIMIT 15")
    parts = ["Pillars (key: name, current performance weight):\n" +
             "\n".join(f"- {p['key']}: {p['name']} (weight {p.get('weight', 1)})" for p in pillars if p.get("active", True))]
    if insights:
        parts.append("What we learned from our own analytics:\n" + "\n".join(f"- {t}" for t in insights))
    if outliers:
        parts.append("Competitor outliers (views vs their channel median). Use as demand signals, never copy titles:\n" +
                     "\n".join(f"- {o['title']} ({o['outlier']:.1f}x, {o['ch']})" for o in outliers))
    if trends:
        parts.append("Current topics:\n" + "\n".join(f"- {t['topic']}: {t['why']}" for t in trends))
    if questions:
        parts.append("Viewer questions from our comments:\n" + "\n".join(f"- {q['text'][:200]}" for q in questions))
    parts.append("Already in the pool or produced (do NOT repeat these topics):\n" + "\n".join(f"- {t}" for t in used))
    return "\n\n".join(parts)


def generate(n: int = 20, kind: str = "long", focus: str = "") -> int:
    if not llm.available():
        db.log("warn", "ideas", "no ANTHROPIC_API_KEY: idea generation skipped")
        return 0
    prompt = (f"{_context()}\n\nPropose {n} new {kind}-form video ideas. Spread them across pillars, weighted toward "
              f"higher-weight pillars. {focus}".strip())
    res = llm.generate_json(SYSTEM, prompt, IDEA_SCHEMA, effort="medium", est_usd=0.35, purpose="ideas")
    added = 0
    for it in res.get("ideas", []):
        it["kind"] = kind
        it["cost_usd"] = 0.6 if kind == "long" else 0.15
        if add(it, it.get("source") or "llm"):
            added += 1
    db.log("info", "ideas", f"generated {added}/{len(res.get('ideas', []))} new {kind} ideas")
    return added


def followups(c: dict) -> int:
    """A video beat the channel baseline: ask for 4 genuinely different follow-ups on the same demand."""
    focus = (f"Our video '{c['title']}' performed {c['ratio']}x better than our baseline. Propose follow-ups that "
             "serve the same viewer intent from a different angle (other age group, other country, the opposite "
             "question, a deeper calculation). Mark them with a high viral_score only if the chart is surprising.")
    if not llm.available():
        return 0
    prompt = f"{_context()}\n\n{focus}\nPropose 4 long-form ideas."
    res = llm.generate_json(SYSTEM, prompt, IDEA_SCHEMA, effort="medium", est_usd=0.25, purpose="followups")
    n = 0
    for it in res.get("ideas", [])[:4]:
        it["kind"], it["source"], it["cost_usd"] = "long", "followup", 0.6
        if add(it, "followup"):
            n += 1
    return n


def ensure_pool() -> dict:
    target = int(config.get("automation.min_idea_pool", 40))
    out = {}
    if pool_size("long") == 0 and pool_size("short") == 0:
        out["seed"] = import_seed()
    for kind, tgt in (("long", target), ("short", max(10, target // 3))):
        have = pool_size(kind)
        if have < tgt:
            out[kind] = generate(min(25, tgt - have + 5), kind)
    return out

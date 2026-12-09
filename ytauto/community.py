"""Community management: read comments, classify them, draft replies, learn from them.

Policy (deliberately conservative):
- Replies are DRAFTS by default. They are posted only after you approve them in the dashboard or
  Telegram (/approve <n>), unless `community.auto_reply` is turned on in Settings, and even then only
  for plain factual questions, at most `community.max_auto_replies_per_day` per day.
- No promotional replies, no copy-paste replies, never on other channels.
- "correction" comments (a viewer says a number is wrong) are raised as an action for you and checked
  by the fact-checker before anything else happens.
- Spam is only labelled; hiding or removing it is your call in Studio.
"""
from __future__ import annotations

import json

from . import config, db, llm

SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "comment_id": {"type": "string"},
            "category": {"type": "string", "enum": ["question", "correction", "suggestion", "praise", "criticism",
                                                     "discussion", "spam", "other"]},
            "reply": {"type": "string"},
            "video_idea": {"type": "string"},
        },
        "required": ["comment_id", "category", "reply", "video_idea"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}

SYSTEM = """You help the creator of "Money, Plotted" (data-driven personal finance explainers) handle comments.
Classify each comment. Write a reply ONLY for question, correction, suggestion and thoughtful criticism or
praise; otherwise reply "". Replies: 1-3 sentences, warm, specific to what they wrote, factual, at most one emoji,
no links, no self-promotion, never personalised financial advice ("it depends on your situation; the
general math is..."). For corrections, thank them and say we are checking the numbers (do not concede or
argue before checking). video_idea: if the comment suggests a topic we could chart, write it as a short
honest video title, else ""."""


def classify_new(limit: int = 60) -> int:
    rows = db.q("SELECT c.comment_id, c.text, v.title FROM comments c LEFT JOIN videos v ON v.youtube_id=c.video_id "
                "WHERE c.category IS NULL ORDER BY c.published_at DESC LIMIT ?", (limit,))
    if not rows or not llm.available():
        return 0
    payload = [{"comment_id": r["comment_id"], "video": r["title"] or "", "text": (r["text"] or "")[:600]} for r in rows]
    res = llm.generate_json(SYSTEM, json.dumps(payload, ensure_ascii=False), SCHEMA,
                            model=config.get("llm.fast_model", "claude-haiku-5-5"), effort="low",
                            est_usd=0.02, purpose="comments")
    from .research import ideas
    n = 0
    for it in res.get("items", []):
        db.ex("UPDATE comments SET category=?, reply_draft=?, reply_status=? WHERE comment_id=?",
              (it["category"], it["reply"], "draft" if it["reply"] else "none", it["comment_id"]))
        n += 1
        if it["category"] == "correction":
            c = db.q1("SELECT text, video_id FROM comments WHERE comment_id=?", (it["comment_id"],))
            db.log("action", "community", f"İzleyici {c['video_id']} videosunda olası bir hata bildirdi: \"{c['text'][:200]}\". "
                   "Kontrol edin; doğruysa sabit yoruma ve açıklamaya düzeltme ekleyin.", {"comment_id": it["comment_id"]})
        if it["video_idea"]:
            ideas.add({"title": it["video_idea"], "topic": it["video_idea"], "pillar": "run_the_numbers",
                       "kind": "long", "viral_score": 50, "search_score": 55, "rationale": "viewer request"}, "comment")
    return n


def auto_reply() -> int:
    if not config.get("community.auto_reply", False):
        return 0
    cap = int(config.get("community.max_auto_replies_per_day", 10))
    today = db.q1("SELECT COUNT(*) n FROM events WHERE module='community' AND message LIKE 'auto-replied%' "
                  "AND ts >= date('now')")["n"]
    from .publishing import youtube
    n = 0
    for r in db.q("SELECT comment_id, reply_draft FROM comments WHERE reply_status='draft' AND category='question' "
                  "ORDER BY likes DESC LIMIT ?", (max(0, cap - today),)):
        youtube.reply_comment(r["comment_id"], r["reply_draft"])
        db.log("info", "community", f"auto-replied to {r['comment_id']}")
        n += 1
    return n


def approve(comment_id: str, text: str | None = None):
    from .publishing import youtube
    r = db.q1("SELECT reply_draft FROM comments WHERE comment_id=?", (comment_id,))
    youtube.reply_comment(comment_id, text or r["reply_draft"])


def run() -> dict:
    from .publishing import youtube
    if not youtube.configured() or not db.q1("SELECT 1 FROM videos WHERE youtube_id IS NOT NULL "
                                             "AND youtube_id NOT LIKE 'DRYRUN%'"):
        return {}
    fetched = youtube.fetch_comments()
    classified = classify_new()
    replied = auto_reply()
    return {"fetched": fetched, "classified": classified, "auto_replied": replied}

"""Telegram: notifications to your phone + simple remote control.

Setup (2 minutes, free): talk to @BotFather -> /newbot -> copy the token into TELEGRAM_BOT_TOKEN.
Send any message to your bot, then run `python -m ytauto.cli telegram-chat-id` to get TELEGRAM_CHAT_ID.
Only messages from that chat id are obeyed.

Commands: /status /queue /ypp /costs /pause /resume /produce /ideas /approve <n> /drafts /help
"""
from __future__ import annotations

import json

import requests

from . import config, db

API = "https://api.telegram.org/bot{token}/{method}"
ICON = {"error": "🔴", "action": "🟡", "warn": "🟠", "info": "🟢"}


def configured() -> bool:
    return bool(config.secret("TELEGRAM_BOT_TOKEN") and config.secret("TELEGRAM_CHAT_ID")) and \
        bool(config.get("notifications.telegram", True))


def _call(method: str, **params):
    token = config.secret("TELEGRAM_BOT_TOKEN")
    r = requests.post(API.format(token=token, method=method), json=params, timeout=30)
    r.raise_for_status()
    return r.json()


def send(text: str, silent: bool = False) -> bool:
    if not configured():
        return False
    for i in range(0, len(text), 3900):
        _call("sendMessage", chat_id=config.secret("TELEGRAM_CHAT_ID"), text=text[i:i + 3900],
              disable_web_page_preview=True, disable_notification=silent)
    return True


def flush() -> int:
    """Push un-notified errors and required actions (and warnings, batched) to Telegram."""
    rows = db.q("SELECT * FROM events WHERE notified=0 AND level IN ('error','action','warn') ORDER BY id LIMIT 30")
    if not rows:
        return 0
    if configured():
        urgent = [r for r in rows if r["level"] in ("error", "action")]
        warns = [r for r in rows if r["level"] == "warn"]
        lines = [f"{ICON[r['level']]} [{r['module']}] {r['message']}" for r in urgent]
        if warns:
            lines.append(f"🟠 {len(warns)} uyarı: " + " | ".join(w["message"][:80] for w in warns[:5]))
        send("Money, Plotted\n" + "\n".join(lines), silent=not urgent)
    db.ex(f"UPDATE events SET notified=1 WHERE id IN ({','.join(str(r['id']) for r in rows)})")
    return len(rows)


# ------------------------------------------------------------------ remote control
def _status() -> str:
    from . import report
    return report.status_text()


def _queue() -> str:
    rows = db.q("SELECT id, kind, status, slot_at FROM videos WHERE status NOT IN ('published','cancelled') "
                "ORDER BY slot_at LIMIT 15")
    return "\n".join(f"{config.local_time(r['slot_at'])} {r['kind']} {r['status']} {r['id'][11:50]}"
                     for r in rows) or "Kuyruk boş"


def _drafts() -> str:
    rows = db.q("SELECT rowid n, text, reply_draft FROM comments WHERE reply_status='draft' ORDER BY likes DESC LIMIT 5")
    if not rows:
        return "Yanıt taslağı yok."
    return "\n\n".join(f"#{r['n']} 💬 {r['text'][:160]}\n↪ {r['reply_draft']}" for r in rows) + "\n\nGöndermek için: /approve <n>"


def handle(cmd: str, arg: str) -> str:
    if cmd == "/status":
        return _status()
    if cmd == "/queue":
        return _queue()
    if cmd == "/ypp":
        p = db.get_setting("ypp_progress") or {}
        f = p.get("full", {})
        return ("YPP\n" + "\n".join(f"{k}: {v.get('value')} / {v.get('target')} (ETA {v.get('eta', '-')})" for k, v in f.items())) if f else "Henüz veri yok"
    if cmd == "/costs":
        from . import costs
        return (f"Bugün ${costs.spent('day'):.2f} / ${config.get('budget.daily_usd')}\n"
                f"Bu ay ${costs.spent('month'):.2f} / ${config.get('budget.monthly_usd')}")
    if cmd == "/pause":
        config.set_override("automation.enabled", False)
        return "⏸ Otomasyon durduruldu. Yüklenmiş/planlı videolara dokunulmadı. Devam için /resume"
    if cmd == "/resume":
        config.set_override("automation.enabled", True)
        return "▶️ Otomasyon devam ediyor."
    if cmd == "/produce":
        db.set_setting("force_produce", True)
        return "Sıradaki planlı video bir sonraki döngüde (en geç 30 dk) üretilecek."
    if cmd == "/ideas":
        rows = db.q("SELECT title, priority FROM ideas WHERE status='new' AND kind='long' ORDER BY priority DESC LIMIT 10")
        return "\n".join(f"{r['priority']:.0f} {r['title']}" for r in rows) or "Fikir yok"
    if cmd == "/drafts":
        return _drafts()
    if cmd == "/approve" and arg.isdigit():
        r = db.q1("SELECT comment_id FROM comments WHERE rowid=?", (int(arg),))
        if not r:
            return "Bulunamadı"
        from . import community
        community.approve(r["comment_id"])
        return "Yanıt gönderildi ✅"
    return ("Komutlar: /status durum · /queue kuyruk · /ypp · /costs harcama · /ideas fikirler · /drafts yanıt taslakları · "
            "/approve <n> yanıtı gönder · /pause durdur · /resume devam · /produce şimdi üret")


def process_commands() -> int:
    if not configured():
        return 0
    offset = db.get_setting("telegram_offset", 0)
    res = _call("getUpdates", offset=offset, timeout=0, allowed_updates=["message"])
    n = 0
    for upd in res.get("result", []):
        offset = upd["update_id"] + 1
        msg = upd.get("message") or {}
        if str(msg.get("chat", {}).get("id")) != str(config.secret("TELEGRAM_CHAT_ID")):
            continue  # ignore strangers
        text = (msg.get("text") or "").strip()
        if not text.startswith("/"):
            continue
        cmd, _, arg = text.partition(" ")
        try:
            send(handle(cmd.split("@")[0].lower(), arg.strip()))
        except Exception as e:
            send(f"Komut başarısız: {e}")
        n += 1
    db.set_setting("telegram_offset", offset)
    return n


def chat_id_helper() -> str:
    res = _call("getUpdates")
    chats = {str(u["message"]["chat"]["id"]): u["message"]["chat"].get("first_name", "") for u in res.get("result", [])
             if "message" in u}
    return json.dumps(chats, ensure_ascii=False)

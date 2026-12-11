"""Telegram: notifications to your phone + simple remote control.

Setup (2 minutes, free): talk to @BotFather -> /newbot -> copy the token into TELEGRAM_BOT_TOKEN.
Send any message to your bot, then run `python -m ytauto.cli telegram-chat-id` to get TELEGRAM_CHAT_ID.
Only messages from that chat id are obeyed.

Commands: /status /queue /ypp /costs /pause /resume /produce /ideas /approve <n> /drafts /help
"""
from __future__ import annotations

import html as html_lib
import json

import requests

from . import config, db

API = "https://api.telegram.org/bot{token}/{method}"


def configured() -> bool:
    return bool(config.secret("TELEGRAM_BOT_TOKEN") and config.secret("TELEGRAM_CHAT_ID")) and \
        bool(config.get("notifications.telegram", True))


def _call(method: str, **params):
    token = config.secret("TELEGRAM_BOT_TOKEN")
    r = requests.post(API.format(token=token, method=method), json=params, timeout=30)
    r.raise_for_status()
    return r.json()


def send(text: str, silent: bool = False, html: bool = False) -> bool:
    if not configured():
        return False
    chunks, cur = [], ""
    for line in text.split("\n"):      # split on line ends so HTML tags are never cut
        if cur and len(cur) + len(line) + 1 > 3900:
            chunks.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    chunks.append(cur)
    for c in chunks:
        params = {"chat_id": config.secret("TELEGRAM_CHAT_ID"), "text": c,
                  "disable_web_page_preview": True, "disable_notification": silent}
        if html:
            params["parse_mode"] = "HTML"
        _call("sendMessage", **params)
    return True


def _esc(t) -> str:
    return html_lib.escape(str(t), quote=False)


def _short(t: str, n: int = 110) -> str:
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " …"


def _data(r) -> dict:
    d = r["data"] if "data" in r.keys() else None
    if isinstance(d, dict):
        return d
    try:
        return json.loads(d or "{}") or {}
    except (TypeError, ValueError):
        return {}


def format_action(r) -> str:
    """One owner action as its own clean message."""
    d = _data(r)
    if d.get("type") == "schedule":
        yid = d.get("youtube_id", "")
        when = d.get("when") or "hemen (saati geçti)"
        return (f"📅 <b>ZAMANLAMA GEREKİYOR</b>\n\n"
                f"🎬 <b>{_esc(d.get('title', ''))}</b>\n"
                f"Tür: {_esc(d.get('kind', ''))}\n\n"
                f"🕗 <b>{_esc(when)}</b>  (Türkiye saati)\n\n"
                f"Nasıl: Studio'da aç → Görünürlük → Zamanla → bu saati gir → Zamanla\n"
                f"Saat geçtiyse: hemen <i>Herkese açık</i> yap.\n\n"
                f"👉 <a href=\"https://studio.youtube.com/video/{_esc(yid)}/edit\">Studio'da aç</a>")
    if d.get("type") == "pin":
        yid = d.get("youtube_id", "")
        return (f"📌 <b>YORUMU SABİTLE</b>\n\n"
                f"🎬 <b>{_esc(d.get('title', ''))}</b>\n"
                f"Video yayında, kaynakları içeren ilk yorum gönderildi.\n\n"
                f"Nasıl: videoyu aç → Yorumlar → kanalın yorumu → ⋮ → Sabitle\n\n"
                f"👉 <a href=\"https://www.youtube.com/watch?v={_esc(yid)}\">Videoyu aç</a>")
    return f"🟡 <b>YAPILACAK</b>\n\n{_esc(r['message'])}"


def format_errors(rows) -> str:
    lines = [f"• <b>{_esc(r['module'])}</b>: {_esc(_short(r['message'], 160))}" for r in rows]
    return "🔴 <b>HATA</b>\n\n" + "\n".join(lines) + "\n\nSistem tekrar deneyecek; gerekirse ben düzeltirim."


def format_warns(rows) -> str:
    lines = [f"• {_esc(r['module'])}: {_esc(_short(r['message']))}" for r in rows[:5]]
    more = f"\n• … ve {len(rows) - 5} uyarı daha" if len(rows) > 5 else ""
    return "🟠 <b>Küçük uyarılar</b> (senden işlem gerekmiyor)\n\n" + "\n".join(lines) + more


def flush() -> int:
    """Push un-notified owner actions (one message each), errors and warnings (batched) to Telegram."""
    rows = db.q("SELECT * FROM events WHERE notified=0 AND level IN ('error','action','warn') ORDER BY id LIMIT 30")
    if not rows:
        return 0
    if configured():
        for r in rows:
            if r["level"] == "action":
                send(format_action(r), html=True)
        errs = [r for r in rows if r["level"] == "error"]
        if errs:
            send(format_errors(errs), html=True)
        warns = [r for r in rows if r["level"] == "warn"]
        if warns:
            send(format_warns(warns), silent=True, html=True)
    db.ex(f"UPDATE events SET notified=1 WHERE id IN ({','.join(str(r['id']) for r in rows)})")
    return len(rows)


def test_message() -> int:
    """Send one example of each message type, clearly marked as a test."""
    send("🧪 <b>TEST</b>: yeni bildirim görünümü.\nAşağıdaki 4 mesaj <b>örnektir</b>, işlem yapma.", html=True)
    ex = {"module": "youtube", "level": "action"}
    send(format_action({**ex, "message": "", "data": {"type": "schedule", "youtube_id": "ORNEK",
                        "title": "Örnek: What a 1% fee costs over 40 years", "kind": "Short",
                        "when": "13.12.2026 Pazar 20:00"}}), html=True)
    send(format_action({**ex, "message": "", "data": {"type": "pin", "youtube_id": "ORNEK",
                        "title": "Örnek: The saver who quit at 35 still wins", "kind": "Uzun video"}}), html=True)
    send(format_errors([{"module": "örnek", "message": "Örnek hata mesajı: bağlantı zaman aşımına uğradı"}]), html=True)
    send(format_warns([{"module": "analytics", "message": "Örnek uyarı: yeni video için izlenme verisi henüz yok"}]),
         silent=True, html=True)
    return 5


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

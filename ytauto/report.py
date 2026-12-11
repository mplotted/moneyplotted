"""Daily and weekly reports (Telegram + dashboard). Numbers come from the DB only; nothing is estimated here."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import config, costs, db

UTC = timezone.utc


def _counts() -> dict:
    rows = db.q("SELECT status, kind, COUNT(*) n FROM videos GROUP BY status, kind")
    out = {}
    for r in rows:
        out.setdefault(r["status"], {})[r["kind"]] = r["n"]
    return out


def status_text() -> str:
    c = _counts()
    info = db.get_setting("channel_info") or {}
    last = db.get_setting("last_cycle") or {}
    nxt = db.q1("SELECT id, slot_at FROM videos WHERE status IN ('ready','scheduled') ORDER BY slot_at LIMIT 1")
    fmt = lambda s: ", ".join(f"{k} {v}" for k, v in c.get(s, {}).items()) or "0"
    lines = [
        f"{'▶️ çalışıyor' if config.get('automation.enabled', True) else '⏸ durduruldu'} | son döngü {config.local_time(last.get('at'))}",
        f"Abone {info.get('subs', '-')} | izlenme {info.get('views', '-')} | video {info.get('videos', '-')}",
        f"Hazır: {fmt('ready')} | yüklendi/planlı: {fmt('scheduled')} | üretimde: "
        f"{sum(sum(c.get(s, {}).values()) for s in ('planned', 'scripted', 'rendered'))}",
        f"Yayında: {fmt('published')} | QC hatası: {fmt('qc_failed')} | başarısız: {fmt('failed')}",
        f"Sıradaki: {nxt['id'][11:60]} @ {config.local_time(nxt['slot_at'])} (TR)" if nxt else "Sıradaki: hazır video yok",
        f"Harcama bugün ${costs.spent('day'):.2f}/{config.get('budget.daily_usd')} | ay ${costs.spent('month'):.2f}/{config.get('budget.monthly_usd')}",
        f"YouTube kotası bugün {costs.quota_used()}/{costs.YT_DAILY_QUOTA}",
    ]
    return "\n".join(lines)


def daily_text() -> str:
    y = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    d = db.q1("SELECT * FROM channel_daily WHERE day <= ? ORDER BY day DESC LIMIT 1", (y,))
    parts = ["📊 Money, Plotted: günlük rapor", status_text()]
    if d:
        parts.append(f"{d['day']}: {d['views'] or 0} izlenme, {(d['minutes'] or 0) / 60:.1f} izlenme saati, "
                     f"+{d['subs_gained'] or 0}/-{d['subs_lost'] or 0} abone")
    p = db.get_setting("ypp_progress") or {}
    if p.get("full"):
        f = p["full"]
        parts.append(f"YPP: abone {f['subs']['value']}/{f['subs']['target']} (tahmini {f['subs']['eta']}), "
                     f"izlenme saati {f['watch_hours']['value']}/{f['watch_hours']['target']} (tahmini {f['watch_hours']['eta']})")
    errs = db.q("SELECT module, message FROM events WHERE level='error' AND ts >= datetime('now','-1 day') LIMIT 5")
    if errs:
        parts.append("Hatalar (24 saat):\n" + "\n".join(f"- {e['module']}: {e['message'][:120]}" for e in errs))
    acts = db.q("SELECT message FROM events WHERE level='action' AND ts >= datetime('now','-3 day') ORDER BY id DESC LIMIT 5")
    if acts:
        parts.append("Sizden beklenenler:\n" + "\n".join(f"• {a['message'].splitlines()[0][:160]}" for a in acts))
    return "\n\n".join(parts)


def weekly_text() -> str:
    since = (datetime.now(UTC) - timedelta(days=7)).isoformat()
    pub = db.q("SELECT id, title, kind FROM videos WHERE published_at >= ?", (since,))
    from .analytics.fetch import latest_metrics
    lm = latest_metrics()
    ranked = sorted(pub, key=lambda v: -(lm.get(v["id"], {}).get("views") or 0))
    dec = db.q("SELECT summary FROM decisions WHERE ts >= ? ORDER BY id DESC LIMIT 8", (since,))
    ins = db.q("SELECT text FROM insights WHERE ts >= ? ORDER BY id DESC LIMIT 5", (since,))
    wk = db.q1("SELECT SUM(views) v, SUM(minutes) m, SUM(subs_gained)-SUM(subs_lost) s FROM channel_daily WHERE day >= ?",
               (since[:10],)) or {}
    parts = ["🗓 Haftalık rapor",
             f"İzlenme {wk.get('v') or 0} | izlenme saati {(wk.get('m') or 0) / 60:.1f} | net abone {wk.get('s') or 0}",
             f"Bu hafta yayınlanan: {len(pub)}"]
    for v in ranked[:5]:
        m = lm.get(v["id"], {})
        parts.append(f"- {v['title'][:60]} | {m.get('views', 0)} izlenme, ort. %{m.get('avg_view_pct') or 0:.0f} izlendi")
    if dec:
        parts.append("Alınan kararlar:\n" + "\n".join(f"- {d['summary'][:150]}" for d in dec))
    if ins:
        parts.append("Yeni öğrenilenler:\n" + "\n".join(f"- {i['text'][:150]}" for i in ins))
    parts.append(f"Bu ay harcama: ${costs.spent('month'):.2f}")
    return "\n\n".join(parts)


def maybe_send() -> str:
    from . import notify
    now = datetime.now(UTC)
    hour = int(config.get("notifications.daily_report_hour_utc", 7))
    today = now.date().isoformat()
    sent = ""
    if now.hour >= hour and db.get_setting("daily_report_day") != today:
        notify.send(daily_text(), silent=True)
        db.set_setting("daily_report_day", today)
        sent = "daily"
        wd = config.get("notifications.weekly_report_weekday", "mon")
        if ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][now.weekday()] == wd:
            notify.send(weekly_text(), silent=True)
            sent += "+weekly"
    return sent

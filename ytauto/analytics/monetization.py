"""YPP progress tracker and forecast (thresholds from config; verify in YouTube Studio > Earn)."""
from __future__ import annotations

from datetime import date, timedelta

from .. import config, db


def progress() -> dict:
    y = config.load()["ypp"]
    info = db.get_setting("channel_info") or {}
    subs = info.get("subs") or (db.q1("SELECT subs FROM channel_daily WHERE subs IS NOT NULL ORDER BY day DESC LIMIT 1") or {}).get("subs") or 0
    today = date.today()
    d365 = (today - timedelta(days=365)).isoformat()
    d90 = (today - timedelta(days=90)).isoformat()
    # long-form watch hours: per-video cumulative minutes of long videos published within the window
    rows = db.q("SELECT v.kind, m.minutes, m.views FROM video_metrics m JOIN videos v ON v.id=m.video_id "
                "JOIN (SELECT video_id, MAX(day) d FROM video_metrics GROUP BY video_id) x "
                "ON m.video_id=x.video_id AND m.day=x.d WHERE COALESCE(v.published_at,'') >= ?", (d365,))
    long_hours = sum((r["minutes"] or 0) for r in rows if r["kind"] == "long") / 60
    rows90 = db.q("SELECT v.kind, m.views FROM video_metrics m JOIN videos v ON v.id=m.video_id "
                  "JOIN (SELECT video_id, MAX(day) d FROM video_metrics GROUP BY video_id) x "
                  "ON m.video_id=x.video_id AND m.day=x.d WHERE COALESCE(v.published_at,'') >= ?", (d90,))
    short_views = sum((r["views"] or 0) for r in rows90 if r["kind"] == "short")
    # growth rates over the last 28 days
    hist = db.q("SELECT day, subs FROM channel_daily WHERE subs IS NOT NULL ORDER BY day DESC LIMIT 29")
    subs_rate = ((hist[0]["subs"] - hist[-1]["subs"]) / max(1, len(hist) - 1)) if len(hist) > 7 else None
    mins = db.q("SELECT SUM(minutes) s FROM channel_daily WHERE day >= ?", ((today - timedelta(days=28)).isoformat(),))
    hours_rate = ((mins[0]["s"] or 0) / 60 / 28) if mins and mins[0]["s"] else None

    def eta(cur, target, rate):
        if cur >= target:
            return "ulaşıldı"
        if not rate or rate <= 0:
            return "yeterli veri yok"
        days = (target - cur) / rate
        return (today + timedelta(days=int(days))).isoformat() if days < 3650 else "bu hızla 10 yıldan uzun"

    full = {
        "subs": {"value": subs, "target": y["subs"], "eta": eta(subs, y["subs"], subs_rate)},
        "watch_hours": {"value": round(long_hours, 1), "target": y["watch_hours_12m"],
                        "eta": eta(long_hours, y["watch_hours_12m"], hours_rate)},
        "shorts_views_90d": {"value": short_views, "target": y["shorts_views_90d"]},
    }
    expanded = {
        "subs": {"value": subs, "target": y["expanded_subs"], "eta": eta(subs, y["expanded_subs"], subs_rate)},
        "watch_hours": {"value": round(long_hours, 1), "target": y["expanded_watch_hours_12m"],
                        "eta": eta(long_hours, y["expanded_watch_hours_12m"], hours_rate)},
        "uploads_90d": {"value": len([v for v in db.videos("published") if (v.get("published_at") or "") >= d90]), "target": 3},
    }
    eligible_full = subs >= y["subs"] and (long_hours >= y["watch_hours_12m"] or short_views >= y["shorts_views_90d"])
    eligible_exp = subs >= y["expanded_subs"] and long_hours >= y["expanded_watch_hours_12m"] and expanded["uploads_90d"]["value"] >= 3
    res = {"full": full, "expanded": expanded, "eligible_full": eligible_full, "eligible_expanded": eligible_exp,
           "rates": {"subs_per_day": subs_rate, "hours_per_day": hours_rate}}
    db.set_setting("ypp_progress", res)
    if eligible_exp and not db.get_setting("ypp_expanded_notified"):
        db.log("action", "ypp", "Genişletilmiş YPP eşikleri karşılandı: YouTube Studio > Para kazanma bölümünden başvurun (AdSense + 2 adımlı doğrulama gerekir).")
        db.set_setting("ypp_expanded_notified", True)
    if eligible_full and not db.get_setting("ypp_full_notified"):
        db.log("action", "ypp", "TAM YPP eşikleri karşılandı: hemen YouTube Studio > Para kazanma bölümünden başvurun.")
        db.set_setting("ypp_full_notified", True)
    return res

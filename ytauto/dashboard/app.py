"""Mobile-first control panel. Runs on the VPS next to the scheduler.

Security: one password (DASHBOARD_PASSWORD) -> signed, HttpOnly, SameSite=Strict session cookie
(DASHBOARD_SECRET); every POST carries a CSRF token; login attempts are rate limited; media files are
served only from the videos folder. Put it behind HTTPS (Caddy in docker-compose does this for you).
"""
from __future__ import annotations

import hmac
import json
import secrets
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .. import config, costs, db

HERE = Path(__file__).parent
UTC = timezone.utc
STATUS_TR = {"planned": "Planlandı", "scripted": "Senaryo hazır", "rendered": "Render edildi", "qc_failed": "QC hatası",
             "ready": "Hazır", "uploading": "Yükleniyor", "scheduled": "Yüklendi / planlı", "published": "Yayında",
             "cancelled": "İptal", "failed": "Başarısız"}


def sparkline(values: list[float], w: int = 300, h: int = 60, color: str = "#2EE59D") -> str:
    vals = [float(v or 0) for v in values]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1
    pts = " ".join(f"{i * w / (len(vals) - 1):.1f},{h - 4 - (v - lo) / rng * (h - 8):.1f}" for i, v in enumerate(vals))
    return (f'<svg viewBox="0 0 {w} {h}" class="spark" preserveAspectRatio="none">'
            f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{pts}"/></svg>')


class BG:
    """Run long jobs (produce, generate ideas, cycles) off the request thread, one at a time."""
    lock = threading.Lock()
    current = ""

    @classmethod
    def run(cls, name: str, fn, *args) -> bool:
        if not cls.lock.acquire(blocking=False):
            return False

        def work():
            cls.current = name
            try:
                fn(*args)
            except Exception as e:
                db.log("error", "dashboard", f"{name}: {e}")
            finally:
                cls.current = ""
                cls.lock.release()
        threading.Thread(target=work, daemon=True).start()
        return True


def create_app(scheduler: bool = False) -> FastAPI:
    db.init()
    app = FastAPI(title="Money, Plotted", docs_url=None, redoc_url=None, openapi_url=None)
    tpl = Jinja2Templates(directory=str(HERE / "templates"))
    tpl.env.globals.update(STATUS_TR=STATUS_TR, cfg=config.get, json=json)
    tpl.env.filters["money"] = lambda v: f"${(v or 0):,.2f}"
    tpl.env.filters["short"] = lambda s, n=16: (s or "")[:n].replace("T", " ")
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    brand_dir = Path(config.ROOT) / "brand"
    if brand_dir.exists():
        app.mount("/brand", StaticFiles(directory=str(brand_dir)), name="brand")

    secret = config.secret("DASHBOARD_SECRET") or db.get_setting("dashboard_secret")
    if not secret:
        secret = secrets.token_urlsafe(32)
        db.set_setting("dashboard_secret", secret)
    signer = URLSafeTimedSerializer(secret, salt="session")
    attempts: dict[str, list[float]] = defaultdict(list)

    def session(req: Request) -> dict | None:
        tok = req.cookies.get("mp_session")
        if not tok:
            return None
        try:
            return signer.loads(tok, max_age=30 * 86400)
        except BadSignature:
            return None

    def guard(req: Request) -> dict:
        s = session(req)
        if not s:
            raise HTTPException(303, headers={"Location": "/login"})
        return s

    def csrf_ok(req: Request, token: str):
        s = guard(req)
        if not hmac.compare_digest(s.get("csrf", ""), token or ""):
            raise HTTPException(403, "bad csrf token")

    def page(req: Request, name: str, **ctx):
        s = guard(req)
        ctx.update(request=req, csrf=s["csrf"], bg=BG.current, enabled=config.get("automation.enabled", True),
                   actions=db.q1("SELECT COUNT(*) n FROM events WHERE level='action' AND ts>=datetime('now','-3 day')")["n"],
                   active=name.split(".")[0])
        return tpl.TemplateResponse(req, name, ctx)

    def back(url: str = "/", msg: str = ""):
        r = RedirectResponse(url + (("&" if "?" in url else "?") + "msg=" + msg if msg else ""), status_code=303)
        return r

    # ---------------------------------------------------------------- auth
    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request):
        return tpl.TemplateResponse(request, "login.html", {"request": request, "err": request.query_params.get("e")})

    @app.post("/login")
    def login(request: Request, password: str = Form(...)):
        ip = request.client.host if request.client else "?"
        now = time.time()
        attempts[ip] = [t for t in attempts[ip] if now - t < 900]
        if len(attempts[ip]) >= 8:
            raise HTTPException(429, "Too many attempts, wait 15 minutes")
        expected = config.secret("DASHBOARD_PASSWORD")
        if not expected or not hmac.compare_digest(password.encode(), expected.encode()):
            attempts[ip].append(now)
            return RedirectResponse("/login?e=1", status_code=303)
        tok = signer.dumps({"u": "owner", "csrf": secrets.token_urlsafe(16)})
        r = RedirectResponse("/", status_code=303)
        r.set_cookie("mp_session", tok, max_age=30 * 86400, httponly=True, samesite="strict",
                     secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
        return r

    @app.get("/logout")
    def logout():
        r = RedirectResponse("/login", status_code=303)
        r.delete_cookie("mp_session")
        return r

    # ---------------------------------------------------------------- pages
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        from .. import report
        from ..analytics.monetization import progress
        daily = db.q("SELECT * FROM channel_daily ORDER BY day DESC LIMIT 28")[::-1]
        ypp = db.get_setting("ypp_progress") or progress()
        upcoming = db.q("SELECT id, kind, status, slot_at, title FROM videos WHERE status NOT IN ('published','cancelled','failed') "
                        "ORDER BY slot_at LIMIT 8")
        acts = db.q("SELECT id, ts, message FROM events WHERE level='action' ORDER BY id DESC LIMIT 6")
        errs = db.q("SELECT ts, module, message FROM events WHERE level='error' AND ts>=datetime('now','-2 day') ORDER BY id DESC LIMIT 5")
        return page(request, "home.html", status=report.status_text(), info=db.get_setting("channel_info") or {},
                    daily=daily, spark_views=sparkline([d["views"] for d in daily]),
                    spark_subs=sparkline([d["subs"] for d in daily], color="#4DA3FF"),
                    ypp=ypp, upcoming=upcoming, acts=acts, errs=errs, last=db.get_setting("last_cycle") or {},
                    spent_day=costs.spent("day"), spent_month=costs.spent("month"),
                    msg=request.query_params.get("msg", ""))

    @app.get("/videos", response_class=HTMLResponse)
    def videos(request: Request, status: str = ""):
        rows = db.videos(status or None, limit=200)
        counts = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM videos GROUP BY status")}
        return page(request, "videos.html", rows=rows, counts=counts, status=status)

    @app.get("/videos/{vid}", response_class=HTMLResponse)
    def video(request: Request, vid: str):
        v = db.get_video(vid)
        if not v:
            raise HTTPException(404)
        sp = Path(v["dir"]) / "script.json"
        script = json.loads(sp.read_text()) if sp.exists() else None
        jobs = db.q("SELECT * FROM jobs WHERE video_id=? ORDER BY id DESC LIMIT 15", (vid,))
        from ..analytics.fetch import latest_metrics
        return page(request, "video.html", v=v, script=script, jobs=jobs, m=latest_metrics().get(vid, {}),
                    files=sorted(p.name for p in Path(v["dir"]).glob("*") if p.is_file()),
                    costs_rows=db.q("SELECT * FROM costs WHERE video_id=? ORDER BY id", (vid,)),
                    msg=request.query_params.get("msg", ""))

    @app.get("/media/{vid}/{name}")
    def media(request: Request, vid: str, name: str):
        guard(request)
        v = db.get_video(vid)
        if not v or "/" in name or ".." in name:
            raise HTTPException(404)
        p = (Path(v["dir"]) / name).resolve()
        if not str(p).startswith(str(Path(v["dir"]).resolve())) or not p.exists():
            raise HTTPException(404)
        return FileResponse(p)

    @app.post("/videos/{vid}/action")
    def video_action(request: Request, vid: str, action: str = Form(...), csrf: str = Form(""),
                     title: str = Form(""), description: str = Form(""), thumb: int = Form(0), confirm: str = Form("")):
        csrf_ok(request, csrf)
        from .. import pipeline
        from ..publishing import youtube
        v = db.get_video(vid)
        if not v:
            raise HTTPException(404)
        if action == "produce":
            ok = BG.run(f"produce {vid}", pipeline.produce_one, vid)
            return back(f"/videos/{vid}", "Üretim başladı" if ok else "Başka bir iş çalışıyor")
        if action == "rescript":
            db.update_video(vid, status="planned", attempts=0)
            ok = BG.run(f"produce {vid}", pipeline.produce_one, vid)
            return back(f"/videos/{vid}", "Senaryo yeniden yazılıyor" if ok else "Başka bir iş çalışıyor")
        if action == "approve_qc":  # human override after reviewing a QC failure
            if confirm != "yes":
                return back(f"/videos/{vid}", "Onay kutusunu işaretleyin")
            db.update_video(vid, status="ready")
            db.log_decision("override", f"{vid}: QC failure overridden by owner", v["qc"])
            return back(f"/videos/{vid}", "Hazır olarak işaretlendi")
        if action == "upload":
            ok = BG.run(f"upload {vid}", youtube.upload, vid)
            return back(f"/videos/{vid}", "Yükleme başladı" if ok else "Başka bir iş çalışıyor")
        if action == "cancel":
            if confirm != "yes":
                return back(f"/videos/{vid}", "İptal için onay kutusunu işaretleyin")
            youtube.cancel(vid)
            if v.get("idea_id"):
                db.ex("UPDATE ideas SET status='new' WHERE id=?", (v["idea_id"],))
            return back(f"/videos/{vid}", "İptal edildi (YouTube'da özel olarak kaldı, silinmedi)")
        if action == "meta":
            meta = v["meta"]
            if title:
                meta["title"] = title[:100]
            if description:
                meta["description"] = description.replace("<", "").replace(">", "")[:4900]
            meta["thumbnail_choice"] = thumb
            db.update_video(vid, meta=meta, title=meta.get("title", v["title"]))
            if v.get("youtube_id") and not v["youtube_id"].startswith("DRYRUN"):
                BG.run(f"update {vid}", lambda: (youtube.update_snippet(vid, meta.get("title"), meta.get("description")),
                                                 youtube.set_thumbnail(vid, thumb)))
            db.log_decision("edit", f"{vid}: metadata edited by owner")
            return back(f"/videos/{vid}", "Kaydedildi")
        if action == "reslot":
            free = [s for s, k in pipeline.upcoming_slots(21) if k == v["kind"] and s.isoformat() not in pipeline._taken_slots()]
            if free:
                db.update_video(vid, slot_at=free[0].isoformat())
            return back(f"/videos/{vid}", "Yeni slot atandı" if free else "Boş slot yok")
        raise HTTPException(400, "unknown action")

    @app.get("/calendar", response_class=HTMLResponse)
    def calendar(request: Request):
        from .. import pipeline
        taken = {r["slot_at"]: r for r in db.q("SELECT id, kind, status, slot_at, title FROM videos WHERE slot_at IS NOT NULL "
                                               "AND status NOT IN ('cancelled','failed')")}
        slots = [(s, k, taken.get(s.isoformat())) for s, k in pipeline.upcoming_slots(21)]
        past = db.q("SELECT id, kind, status, slot_at, title FROM videos WHERE slot_at < ? ORDER BY slot_at DESC LIMIT 20",
                    (datetime.now(UTC).isoformat(),))
        return page(request, "calendar.html", slots=slots, past=past)

    @app.get("/ideas", response_class=HTMLResponse)
    def ideas_page(request: Request, kind: str = "long", status: str = "new"):
        rows = db.q("SELECT * FROM ideas WHERE kind=? AND status=? ORDER BY priority DESC LIMIT 200", (kind, status))
        return page(request, "ideas.html", rows=rows, kind=kind, status=status,
                    pillars=config.get("content.pillars", []), msg=request.query_params.get("msg", ""))

    @app.post("/ideas/action")
    def ideas_action(request: Request, action: str = Form(...), csrf: str = Form(""), idea_id: int = Form(0),
                     title: str = Form(""), pillar: str = Form("math_of"), kind: str = Form("long"), n: int = Form(15)):
        csrf_ok(request, csrf)
        from ..research import ideas
        if action == "reject":
            ideas.mark(idea_id, "rejected")
        elif action == "restore":
            ideas.mark(idea_id, "new")
        elif action == "boost":
            db.ex("UPDATE ideas SET priority=priority+25 WHERE id=?", (idea_id,))
        elif action == "add" and title.strip():
            ok = ideas.add({"title": title.strip(), "topic": title.strip(), "pillar": pillar, "kind": kind,
                            "viral_score": 60, "search_score": 60}, "manual")
            if ok:
                db.ex("UPDATE ideas SET priority=priority+30 WHERE id=?", (ok,))
            return back(f"/ideas?kind={kind}", "Eklendi" if ok else "Benzer bir fikir zaten var")
        elif action == "generate":
            ok = BG.run("generate ideas", ideas.generate, max(5, min(30, n)), kind)
            return back(f"/ideas?kind={kind}", "Fikir üretimi başladı" if ok else "Başka bir iş çalışıyor")
        return back(f"/ideas?kind={kind}")

    @app.get("/analytics", response_class=HTMLResponse)
    def analytics(request: Request):
        from ..analytics.fetch import latest_metrics
        daily = db.q("SELECT * FROM channel_daily ORDER BY day DESC LIMIT 90")[::-1]
        lm = latest_metrics()
        pubs = db.videos("published", limit=100)
        for p in pubs:
            p["m"] = lm.get(p["id"], {})
        pubs.sort(key=lambda p: -(p["m"].get("views") or 0))
        bd = {}
        for r in db.q("SELECT kind, key, value FROM breakdowns WHERE day=(SELECT MAX(day) FROM breakdowns) ORDER BY value DESC"):
            bd.setdefault(r["kind"], []).append(r)
        return page(request, "analytics.html", daily=daily, pubs=pubs, bd=bd,
                    spark_views=sparkline([d["views"] for d in daily], 600, 90),
                    spark_hours=sparkline([(d["minutes"] or 0) / 60 for d in daily], 600, 90, "#FFB020"),
                    insights=db.q("SELECT * FROM insights WHERE active=1 ORDER BY id DESC LIMIT 20"),
                    decisions=db.q("SELECT * FROM decisions ORDER BY id DESC LIMIT 30"),
                    experiments=db.q("SELECT * FROM experiments ORDER BY id DESC LIMIT 20"))

    @app.get("/research", response_class=HTMLResponse)
    def research(request: Request):
        from ..research import competitors
        return page(request, "research.html", comp=competitors.summary(),
                    trends=db.q("SELECT * FROM trends ORDER BY id DESC LIMIT 40"))

    @app.post("/research/action")
    def research_action(request: Request, action: str = Form(...), csrf: str = Form(""), name: str = Form(""),
                        handle: str = Form("")):
        csrf_ok(request, csrf)
        from ..research import competitors, trends
        if action == "add" and name:
            extra = db.get_setting("competitors_extra", [])
            extra.append({"name": name, "handle": handle})
            db.set_setting("competitors_extra", extra)
        elif action == "refresh":
            BG.run("competitors", competitors.refresh)
        elif action == "trends":
            BG.run("trends", trends.refresh, True)
        return back("/research", "Tamam")

    @app.get("/community", response_class=HTMLResponse)
    def community(request: Request):
        rows = db.q("SELECT c.*, v.title vtitle FROM comments c LEFT JOIN videos v ON v.youtube_id=c.video_id "
                    "ORDER BY CASE c.reply_status WHEN 'draft' THEN 0 ELSE 1 END, c.published_at DESC LIMIT 100")
        return page(request, "community.html", rows=rows, msg=request.query_params.get("msg", ""))

    @app.post("/community/action")
    def community_action(request: Request, action: str = Form(...), csrf: str = Form(""), comment_id: str = Form(...),
                         text: str = Form("")):
        csrf_ok(request, csrf)
        from .. import community as cm
        if action == "approve":
            cm.approve(comment_id, text or None)
            return back("/community", "Yanıt gönderildi")
        db.ex("UPDATE comments SET reply_status='skipped' WHERE comment_id=?", (comment_id,))
        return back("/community", "Atlandı")

    @app.get("/money", response_class=HTMLResponse)
    def money(request: Request):
        from ..analytics.monetization import progress
        by_provider = db.q("SELECT provider, ROUND(SUM(usd),2) usd FROM costs WHERE ts >= date('now','start of month') GROUP BY provider")
        daily_cost = db.q("SELECT substr(ts,1,10) d, ROUND(SUM(usd),2) usd FROM costs GROUP BY d ORDER BY d DESC LIMIT 30")
        quota = db.q("SELECT * FROM api_quota ORDER BY day DESC LIMIT 14")
        rev = db.q("SELECT * FROM revenue ORDER BY month DESC, source")
        return page(request, "money.html", ypp=progress(), by_provider=by_provider, daily_cost=daily_cost, quota=quota,
                    rev=rev, spent_day=costs.spent("day"), spent_month=costs.spent("month"),
                    quota_today=costs.quota_used(), quota_max=costs.YT_DAILY_QUOTA)

    @app.post("/money/revenue")
    def add_revenue(request: Request, csrf: str = Form(""), month: str = Form(...), source: str = Form(...),
                    usd: float = Form(...), notes: str = Form("")):
        csrf_ok(request, csrf)
        db.ex("INSERT INTO revenue(month,source,usd,notes) VALUES(?,?,?,?) ON CONFLICT(month,source) DO UPDATE "
              "SET usd=excluded.usd, notes=excluded.notes", (month, source, usd, notes))
        return back("/money")

    @app.get("/logs", response_class=HTMLResponse)
    def logs(request: Request, level: str = ""):
        sql = "SELECT * FROM events" + (" WHERE level=?" if level else "") + " ORDER BY id DESC LIMIT 300"
        return page(request, "logs.html", rows=db.q(sql, (level,) if level else ()), level=level,
                    jobs=db.q("SELECT * FROM jobs ORDER BY id DESC LIMIT 40"))

    @app.get("/settings", response_class=HTMLResponse)
    def settings(request: Request):
        from ..publishing import youtube
        return page(request, "settings.html", c=config.load(), yt_ok=youtube.configured(),
                    secrets_ok={k: bool(config.secret(k)) for k in ("ANTHROPIC_API_KEY", "YT_CLIENT_ID", "YT_REFRESH_TOKEN",
                                                                     "YT_API_KEY", "FRED_API_KEY", "TELEGRAM_BOT_TOKEN",
                                                                     "TELEGRAM_CHAT_ID", "ELEVENLABS_API_KEY")},
                    msg=request.query_params.get("msg", ""))

    @app.post("/settings")
    async def save_settings(request: Request):
        form = await request.form()
        csrf_ok(request, form.get("csrf", ""))
        c = config.load()
        num = lambda k, cast=float: cast(form[k]) if form.get(k) not in (None, "") else None
        changes = {
            "automation.enabled": form.get("enabled") == "on",
            "automation.dry_run": form.get("dry_run") == "on",
            "automation.produce_ahead_days": num("produce_ahead_days", int),
            "automation.max_videos_per_cycle": num("max_videos_per_cycle", int),
            "budget.daily_usd": num("daily_usd"),
            "budget.monthly_usd": num("monthly_usd"),
            "schedule.long.days": form.getlist("long_days") or c["schedule"]["long"]["days"],
            "schedule.long.time": form.get("long_time") or c["schedule"]["long"]["time"],
            "schedule.short.days": form.getlist("short_days"),
            "schedule.short.time": form.get("short_time") or c["schedule"]["short"]["time"],
            "schedule.shorts_per_day": num("shorts_per_day", int),
            "tts.speed": num("tts_speed"),
            "tts.voice": form.get("tts_voice") or c["tts"]["voice"],
            "community.auto_reply": form.get("auto_reply") == "on",
            "publishing.api_audited": form.get("api_audited") == "on",
        }
        pillars = c["content"]["pillars"]
        for p in pillars:
            p["active"] = form.get(f"pillar_{p['key']}") == "on"
            w = form.get(f"weight_{p['key']}")
            if w:
                p["weight"] = max(0.0, min(3.0, float(w)))
        changes["content.pillars"] = pillars
        hard = []
        for k, v in changes.items():
            if v is None:
                continue
            if config.get(k) != v:
                if k == "budget.monthly_usd" and v > float(config.get(k) or 0):
                    hard.append(k)
                config.set_override(k, v)
        if hard:
            db.log("info", "settings", "Budget increased by the owner", {"keys": hard})
        return back("/settings", "Ayarlar kaydedildi")

    # ---------------------------------------------------------------- automation controls
    @app.post("/control")
    def control(request: Request, action: str = Form(...), csrf: str = Form("")):
        csrf_ok(request, csrf)
        from .. import pipeline
        if action == "start":
            config.set_override("automation.enabled", True)
        elif action == "stop":
            config.set_override("automation.enabled", False)
        elif action == "cycle":
            ok = BG.run("cycle", pipeline.run_cycle)
            return back("/", "Döngü başladı" if ok else "Başka bir iş çalışıyor")
        elif action == "produce_next":
            db.set_setting("force_produce", True)
            ok = BG.run("produce next", pipeline.run_cycle, ["plan", "produce"])
            return back("/", "Üretim başladı" if ok else "Başka bir iş çalışıyor")
        elif action == "dismiss":
            db.ex("UPDATE events SET level='action_done' WHERE level='action'")
        return back("/")

    # ---------------------------------------------------------------- YouTube OAuth (works from a phone)
    def _redirect_uri(request: Request) -> str:
        base = config.secret("DASHBOARD_PUBLIC_URL") or str(request.base_url).rstrip("/")
        return base.rstrip("/") + "/auth/callback"

    @app.get("/auth/youtube")
    def auth_start(request: Request):
        s = guard(request)
        from ..publishing import youtube
        if not config.secret("YT_CLIENT_ID"):
            return back("/settings", "Önce YT_CLIENT_ID ve YT_CLIENT_SECRET tanımlayın")
        return RedirectResponse(youtube.auth_url(_redirect_uri(request), s["csrf"]), status_code=303)

    @app.get("/auth/callback")
    def auth_callback(request: Request, code: str = "", state: str = "", error: str = ""):
        s = guard(request)
        if error or not code or not hmac.compare_digest(state, s["csrf"]):
            return back("/settings", "Yetkilendirme iptal edildi veya geçersiz")
        from ..publishing import youtube
        tok = youtube.exchange_code(code, _redirect_uri(request))
        if not tok.get("refresh_token"):
            return back("/settings", "Refresh token gelmedi: myaccount.google.com/permissions üzerinden erişimi kaldırıp tekrar deneyin")
        config.save_secret("YT_REFRESH_TOKEN", tok["refresh_token"])
        info = youtube.channel_info()
        db.log("info", "auth", f"YouTube connected: {info['title']} ({info['id']})")
        return back("/settings", f"Bağlandı: {info['title']}")

    @app.get("/health")
    def health():
        last = db.get_setting("last_cycle") or {}
        return {"ok": True, "last_cycle": last.get("at"), "bg": BG.current}

    # ---------------------------------------------------------------- scheduler
    if scheduler:
        from .. import pipeline

        def loop():
            time.sleep(20)
            while True:
                if BG.lock.acquire(blocking=False):
                    BG.current = "cycle"
                    try:
                        pipeline.run_cycle()
                    except Exception as e:
                        db.log("error", "scheduler", str(e))
                    finally:
                        BG.current = ""
                        BG.lock.release()
                time.sleep(int(config.get("automation.cycle_minutes", 30)) * 60)
        threading.Thread(target=loop, daemon=True, name="scheduler").start()

    return app

"""getoutaviation.com support: public data for the website, the message form, staff sign-in and the Website Inbox.

Public (no sign-in), proxied to getoutaviation.com by the host nginx:
  GET  /api/goa/public/aircraft             GOA's aircraft: tail, role and photo only (specs: /api/goa/staff/aircraft, signed in)
  GET  /api/goa/public/aircraft/{id}/photo  that aircraft's photo
  GET  /api/goa/public/weather              Palmer (PAAQ) METAR from aviationweather.gov, cached 10 minutes
  GET  /api/goa/public/form-token           spam-check time stamp for the message form
  POST /api/goa/public/book                 website message -> GOA Website Inbox (+ email alert)

Staff:
  GET/POST /goa/login    sign in with a SkyForge account (admin or chief pilot)    POST /goa/logout
  GET /goa/inbox         Website Inbox    POST /goa/inbox/{id}  (status, spam)
  GET /goa/static/{name} logo and icons for the GOA pages
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import spamguard
from app.database import get_db
from app.forge.north_ui import _env, icon
from app.goa import service as sv
from app.goa import staff_auth

logger = logging.getLogger("hoodoo.goa.site")
router = APIRouter(include_in_schema=False)
DB = Annotated[Session, Depends(get_db)]
STATIC = Path(__file__).resolve().parent / "static"
AK = ZoneInfo("America/Anchorage")
SERVICES = ["Jump Ship Operations", "Jump Plane Training", "Custom Aviation Solutions", "Other"]
OWN_DOMAINS = ("getoutaviation.com", "hoodooak.com", "heres-hopin-it-opens.com")
INBOX_URL = os.getenv("GOA_INBOX_URL", "https://getoutaviation.com/goa/inbox")
NOTIFY_TO = os.getenv("GOA_NOTIFY_EMAIL", "")  # empty: the HHIO alert mailbox


def _ip(request: Request) -> str:
    from app.routers.storefront import _client_ip
    return _client_ip(request)


def _limit(request: Request, bucket: str, n: int) -> None:
    from app.routers.storefront import _limit as limit
    limit(request, "goa-" + bucket, n)


# ------------------------------------------------------------------ public data
def _engine(a: dict) -> str:
    parts = [a.get("engine_model") or ""]
    if a.get("engine_hp"):
        parts.append(f"{a['engine_hp']} hp")
    return " · ".join(p for p in parts if p)


@router.get("/api/goa/public/aircraft")
def public_aircraft(db: DB):
    """Public: no specs (Shannon, Dec 2026). Signed-in GOA staff get them from /api/goa/staff/aircraft."""
    if not sv.available(db):
        return JSONResponse({"aircraft": []})
    rows = sv._rows(db, """SELECT a.id, a.tail_number, a.jump_plane, (sp.photo_path IS NOT NULL AND sp.photo_path <> '') AS has_photo
                           FROM goa.aircraft a LEFT JOIN goa.aircraft_specs sp ON sp.aircraft_id = a.id
                           WHERE a.status <> 'inactive' ORDER BY a.display_order NULLS LAST, a.tail_number""")
    out = [{"id": r["id"], "tail": r["tail_number"], "role": "Jump Ship / Utility" if r["jump_plane"] else "Training / Utility",
            "photo": f"/api/goa/public/aircraft/{r['id']}/photo" if r["has_photo"] else None} for r in rows]
    return JSONResponse({"aircraft": out}, headers={"Cache-Control": "public, max-age=300"})


def staff_aircraft(db: Session) -> list[dict]:
    if not sv.available(db):
        return []
    rows = sv._rows(db, """SELECT a.id, a.tail_number, a.year, a.make, a.model, a.serial_number, a.engine_model, a.status,
                                  a.current_hobbs, a.current_tach, sp.engine_hp
                           FROM goa.aircraft a LEFT JOIN goa.aircraft_specs sp ON sp.aircraft_id = a.id
                           WHERE a.status <> 'inactive' ORDER BY a.display_order NULLS LAST, a.tail_number""")
    def hrs(r):
        parts = [f"Hobbs {r['current_hobbs']}" if r["current_hobbs"] is not None else "", f"Tach {r['current_tach']}" if r["current_tach"] is not None else ""]
        return " · ".join(p for p in parts if p)
    return [{"id": r["id"], "tail": r["tail_number"], "year": r["year"], "make": r["make"], "model": r["model"],
             "serial": r["serial_number"], "engine": _engine(r), "hours": hrs(r),
             "status_label": "In service" if r["status"] == "active" else "In maintenance"} for r in rows]


@router.get("/api/goa/public/aircraft/{aid:int}/photo")
def public_photo(aid: int, db: DB):
    a = sv.aircraft(db, aid) if sv.available(db) else None
    if not a or a["status"] == "inactive":
        raise HTTPException(status_code=404)
    p = sv.file_path((a.get("specs") or {}).get("photo_path") or "")
    if not p:
        raise HTTPException(status_code=404)
    return FileResponse(p, headers={"Cache-Control": "public, max-age=3600"})


# ------------------------------------------------------------------ weather
_wx: dict = {"at": 0.0, "data": None}
_wx_lock = threading.Lock()
METAR_URL = "https://aviationweather.gov/api/data/metar?ids=PAAQ&format=json"
_COVER = {"CLR": "Clear", "SKC": "Clear", "CAVOK": "Clear", "FEW": "Mostly Clear", "SCT": "Partly Cloudy", "BKN": "Mostly Cloudy", "OVC": "Overcast", "OVX": "Obscured"}
_DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def _parse_metar(m: dict) -> dict:
    t = m.get("temp")
    temp_f = round(t * 9 / 5 + 32) if isinstance(t, (int, float)) else None
    wdir, wspd, wgst = m.get("wdir"), m.get("wspd"), m.get("wgst")
    if not wspd:
        wind = "Calm"
    else:
        d = "Variable" if wdir in ("VRB", None) else _DIRS[int((float(wdir) % 360) / 22.5 + .5) % 16]
        wind = f"{d} {wspd} kt" + (f", gusts {wgst}" if wgst else "")
    vis = m.get("visib")
    vis = f"{vis} SM" if vis not in (None, "") else "--"
    alt = m.get("altim")
    alt = f"{alt * 0.02953:.2f} inHg" if isinstance(alt, (int, float)) else "--"
    clouds = m.get("clouds") or []
    covers = [c.get("cover") for c in clouds if c.get("cover")]
    order = ["OVX", "OVC", "BKN", "SCT", "FEW", "CLR", "SKC", "CAVOK"]
    worst = next((c for c in order if c in covers), None)
    sky = _COVER.get(worst or "CLR", "Clear")
    wx = (m.get("wxString") or "").strip()
    if wx:
        names = {"SN": "Snow", "RA": "Rain", "DZ": "Drizzle", "FG": "Fog", "BR": "Mist", "HZ": "Haze", "FZ": "Freezing", "TS": "Thunderstorm", "SH": "Showers"}
        words = [v for k, v in names.items() if k in wx]
        if words:
            sky = " ".join(dict.fromkeys(words))
    observed = ""
    ts = m.get("obsTime")
    if isinstance(ts, (int, float)):
        observed = datetime.fromtimestamp(ts, AK).strftime("%-I:%M %p %Z")
    return {"ok": True, "temp_f": temp_f, "wind": wind, "vis": vis, "alt": alt, "sky": sky, "observed": observed,
            "raw": m.get("rawOb") or "", "station": "PAAQ"}


@router.get("/api/goa/public/weather")
def public_weather():
    with _wx_lock:
        fresh = _wx["data"] is not None and time.time() - _wx["at"] < 600
        if not fresh and time.time() - _wx.get("tried", 0) > 60:
            _wx["tried"] = time.time()
            try:
                req = urllib.request.Request(METAR_URL, headers={"User-Agent": "GetOutAviation-site/1.0", "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=6) as r:
                    data = json.loads(r.read().decode("utf-8") or "[]")
                if data:
                    _wx["data"], _wx["at"] = _parse_metar(data[0]), time.time()
            except Exception as e:  # network, JSON, unexpected fields: keep the last good one
                logger.warning("PAAQ METAR fetch failed: %s", e)
        data = _wx["data"] or {"ok": False}
    return JSONResponse(data, headers={"Cache-Control": "public, max-age=300"})


# ------------------------------------------------------------------ message form
@router.get("/api/goa/public/form-token")
def form_token():
    return JSONResponse({"ft": spamguard.form_token()}, headers={"Cache-Control": "no-store"})


def _notify(row: dict) -> None:
    from app.hhio import mail as hm
    if not hm.enabled():
        return
    rows = [("Name", row["name"]), ("Email", row["email"]), ("Phone", row["phone"] or ""), ("Inquiry about", row["service"] or ""),
            ("Message", row["message"] or "")]
    hm.send_alert(f"Website message from {row['name']}" + (f" ({row['service']})" if row["service"] else ""), rows, row["email"], INBOX_URL,
                  brand="Get Out Aviation · website", from_name="Get Out Aviation Website", to=NOTIFY_TO or None, accent="#B31942")


@router.post("/api/goa/public/book")
async def book(request: Request, db: DB, background: BackgroundTasks):
    _limit(request, "book", 8)
    form = await request.form()
    wants_json = "application/json" in (request.headers.get("accept") or "")

    def answer(ok: bool, msg: str, status: int = 200):
        if wants_json:
            return JSONResponse({"ok": ok, "message" if ok else "error": msg}, status_code=status)
        return RedirectResponse(("/about?sent=1" if ok else "/about?error=" + quote(msg)) + "#message", status_code=303)

    if form.get("website"):  # honeypot
        return answer(True, "Thanks! We got your message.")
    v = {k: str(form.get(k) or "").strip() for k in ("name", "email", "phone", "service", "preferred_date", "message")}
    if not v["name"] or not v["email"] or "@" not in v["email"]:
        return answer(False, "Please give your name and a working email address.", 400)
    service = v["service"] if v["service"] in SERVICES else ("Other" if v["service"] else None)
    pref = None
    if v["preferred_date"]:
        try:
            pref = datetime.strptime(v["preferred_date"][:10], "%Y-%m-%d").date()
        except ValueError:
            pref = None
    spam = spamguard.check({"name": v["name"], "email": v["email"], "phone": v["phone"], "message": v["message"]},
                           token=str(form.get("ft") or ""), require_token=True, own_domains=OWN_DOMAINS)
    row = {"name": v["name"][:160], "email": v["email"].lower()[:320], "phone": v["phone"][:40] or None, "service": service,
           "preferred_date": pref, "message": v["message"][:4000] or None, "spam": spam[:200] if spam else None, "ip": _ip(request)[:64]}
    rid = db.execute(text("""INSERT INTO goa.web_requests (name, email, phone, service, preferred_date, message, spam_reason, ip)
                             VALUES (:name, :email, :phone, :service, :preferred_date, :message, :spam, :ip) RETURNING id"""), row).scalar()
    db.commit()
    if spam:
        logger.info("goa booking #%s held as spam: %s", rid, spam)
    else:
        background.add_task(_notify, row)
    return answer(True, "Thanks! We got your message and will be in touch soon.")


# ------------------------------------------------------------------ static (logo, icons)
@router.get("/goa/static/{name}")
def goa_static(name: str):
    target = (STATIC / name).resolve()
    if target.parent != STATIC.resolve() or not target.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(target, headers={"Cache-Control": "public, max-age=604800"})


# ------------------------------------------------------------------ staff sign-in
def _next(url: str | None) -> str:
    url = (url or "").strip()
    return url if url.startswith("/goa") and not url.startswith("//") and "\\" not in url else "/goa"


def _login_page(request: Request, error: str = "", login: str = "", nxt: str = "/goa", status: int = 200) -> HTMLResponse:
    body = _env.get_template("goa/login.html").render(request=request, icon=icon, error=error, login=login, next=nxt,
                                                      ready=staff_auth.configured())
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


@router.get("/goa/login")
def login_page(request: Request, next: str = "/goa"):
    return _login_page(request, nxt=_next(next))


@router.post("/goa/login")
async def login_post(request: Request, db: DB):
    from app.forge.north_actions import _same_origin
    _same_origin(request)
    _limit(request, "login", 20)
    form = await request.form()
    login, nxt = str(form.get("username") or ""), _next(str(form.get("next") or ""))
    user, err = staff_auth.sign_in(db, login, str(form.get("password") or ""), _ip(request))
    if not user:
        return _login_page(request, err, login.strip(), nxt, 401)
    staff_auth.start_session(request, user)
    return RedirectResponse(nxt, status_code=303)


@router.post("/goa/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/goa/login?out=1", status_code=303)


# ------------------------------------------------------------------ Website Inbox (staff)
def inbox_rows(db: Session, spam: bool = False) -> list[dict]:
    return sv._rows(db, f"""SELECT * FROM goa.web_requests WHERE spam_reason IS {'NOT ' if spam else ''}NULL
                             ORDER BY (status = 'new') DESC, id DESC LIMIT 200""")


def inbox_new(db: Session) -> int:
    try:
        return int(db.execute(text("SELECT COUNT(*) FROM goa.web_requests WHERE status = 'new' AND spam_reason IS NULL")).scalar() or 0)
    except Exception:
        db.rollback()
        return 0

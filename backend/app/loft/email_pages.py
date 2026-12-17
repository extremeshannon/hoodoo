"""Loft > Customer Emails: every Here's Hopin It Opens email, its switch, previews, reminder lead times, the next
nightly run and the history of what went out. The framework itself is app/hhio/emails.py."""
from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from app.hhio import emails as em
from app.hhio import mail as hm
from app.loft.pages import DB, Editor, Reader, _user, back, render

router = APIRouter(prefix="/loft", include_in_schema=False)


def _ready(db) -> None:
    if not em.available(db):
        raise HTTPException(status_code=503, detail="Customer emails aren't set up in this database yet")


@router.get("/emails")
def emails_page(request: Request, db: DB, user: Reader, tab: str = "types"):
    _ready(db)
    from app.hhio import reminders as rm
    st = em.settings(db)
    ctx = {"types": em.TYPES, "groups": em.GROUPS, "on": {t.key: em.is_on(t.key, db) for t in em.TYPES}, "st": st,
           "leads": em.LEAD_LABELS, "mail_ready": hm.enabled(), "tab": tab, "mailbox": hm.MAILBOX}
    if tab == "next":
        ctx["plan"] = rm.collect(db)
    if tab == "history":
        ctx["hist"] = em.history(db, 300)
    return render(request, "emails", "emails", user, title="Customer Emails", **ctx)


@router.get("/emails/{key}/preview")
def email_preview(key: str, db: DB, user: Reader):
    if key not in em.BY_KEY:
        raise HTTPException(status_code=404)
    subject, html, _ = em.preview(key)
    bar = (f'<div style="font:13px Arial,sans-serif;background:#14232D;color:#fff;padding:8px 14px">Preview with sample data · '
           f'<b>Subject:</b> {subject.replace("<", "&lt;")}</div>')
    return HTMLResponse(bar + html, headers={"Cache-Control": "no-store", "X-Frame-Options": "SAMEORIGIN"})


@router.get("/emails/{key}/preview.txt")
def email_preview_text(key: str, db: DB, user: Reader):
    if key not in em.BY_KEY:
        raise HTTPException(status_code=404)
    subject, _, txt = em.preview(key)
    return HTMLResponse(f"<pre style='white-space:pre-wrap;font:14px monospace'>Subject: {subject}\n\n{txt.replace('<', '&lt;')}</pre>")


@router.post("/emails/{key}/switch")
async def email_switch(request: Request, key: str, db: DB, user: Editor):
    f = dict(await request.form())
    try:
        em.set_on(db, key, f.get("on") == "1")
    except ValueError as e:
        return back(request, "/loft/emails", str(e), "err")
    t = em.BY_KEY[key]
    return back(request, "/loft/emails", f"{t.name}: turned {'ON' if f.get('on') == '1' else 'OFF'}.")


@router.post("/emails/settings")
async def email_settings(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    try:
        em.save_leads(db, f)
    except ValueError as e:
        return back(request, "/loft/emails?tab=settings", str(e), "err")
    return back(request, "/loft/emails?tab=settings", "Reminder settings saved. The next nightly run uses them.")


@router.post("/emails/test")
async def email_test(request: Request, db: DB, user: Editor):
    f = dict(await request.form())
    to = (f.get("to") or "").strip()
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", to):
        return back(request, "/loft/emails", "Enter one email address to send the test to.", "err")
    if not hm.enabled():
        return back(request, "/loft/emails", "The loft mailbox password isn't on the server, so nothing can be sent.", "err")
    key = f.get("key") or ""
    by = _user(user)["name"]
    if key == "all":
        from app.hhio import reminders as rm
        res = rm.test_all(db, to, by=by)
        bad = [k for k, ok in res if not ok]
        return back(request, "/loft/emails", f"{len(res) - len(bad)} test email(s) sent to {to}." + (f" Failed: {', '.join(bad)}." if bad else ""),
                    "err" if bad else "ok")
    t = em.BY_KEY.get(key)
    if not t:
        raise HTTPException(status_code=404)
    ctx = t.sample()
    if t.optout:
        ctx["unsubscribe_url"] = em.SITE + "/unsubscribe?c=0&t=sample"
    if t.staff:
        subject, _, _ = em.render(key, ctx)
        ok = hm.send_alert("[TEST] " + subject, ctx["rows"], None, None, to=to)
    else:
        ok, _ = em.send(db, key, to=to, ctx=ctx, test=True, by=by)
    return back(request, "/loft/emails", f"Test of “{t.name}” sent to {to}." if ok else "The test email didn't go out. Try again.",
                "ok" if ok else "err")


@router.post("/customers/{cid}/invite")
async def customer_invite(request: Request, cid: int, db: DB, user: Editor):
    try:
        to = em.invite(db, cid, _user(user)["name"])
    except ValueError as e:
        db.rollback()
        return back(request, f"/loft/customers?id={cid}", str(e), "err")
    return back(request, f"/loft/customers?id={cid}", f"My Loft invite sent to {to}. The set-password link is good for 7 days.")


@router.post("/customers/{cid}/emails")
async def customer_emails(request: Request, cid: int, db: DB, user: Editor):
    f = dict(await request.form())
    em.set_opt_out(db, cid, f.get("opt_out") == "1", by=_user(user)["name"])
    return back(request, f"/loft/customers?id={cid}", "Reminder and thank-you emails " + ("turned off" if f.get("opt_out") == "1" else "turned on")
                + " for this customer.")

"""Maintenance Development Center pages (/forge/loft/mdc).

Development and review documentation only. Reading needs the Forge view permission; recording review statuses and
feedback needs mfg.admin; recording a checklist approval needs an admin account. Nothing here touches the loft's
operational records (rigs, jump counts, inspections, holds) or SkyForge.
"""
from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from markupsafe import Markup
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.north_actions import actor
from app.forge.router import reader
from app.loft.mdc import store as st
from app.loft.pages import back, render
from app.models import User

router = APIRouter(prefix="/forge/loft/mdc", include_in_schema=False)
editor = actor("mfg.admin")
Reader = Annotated[User, Depends(reader)]
Editor = Annotated[User, Depends(editor)]
DB = Annotated[Session, Depends(get_db)]
BASE = "/forge/loft/mdc"


def page(request: Request, tpl: str, user: User, sec: str, title: str, db: Session, **ctx) -> HTMLResponse:
    return render(request, f"mdc/{tpl}", "mdc", user, title=title, MDC_SECTIONS=st.SECTIONS, sec=sec, STATUSES=st.DEV_STATUSES,
                  TONE=st.STATUS_TONE, can_review=user.role in ("staff", "admin"), can_approve=user.role == "admin",
                  db_ready=st.available(db), **ctx)


def _name(u: User) -> str:
    return u.full_name or u.username or (u.email or "").split("@")[0]


@router.get("")
def overview(request: Request, db: DB, user: Reader):
    s = st.summary(db)
    return page(request, "overview", user, "overview", "Maintenance Development Center", db, S=s, P=st.project(),
                LIB=st.adsb(), MF=st.manufacturers())


@router.get("/section/{slug}")
def section(request: Request, slug: str, db: DB, user: Reader):
    if slug == "overview":
        return overview(request, db, user)
    if slug not in st.SECTION:
        raise HTTPException(status_code=404)
    special = {"adsb": adsb, "manufacturers": manufacturers, "revisions": revisions, "approvals": approvals_page}
    if slug in special:
        return special[slug](request, db, user)
    s = st.summary(db)
    sec_docs = [d for d in s["docs"] if d["section"] == slug]
    return page(request, "section", user, slug, st.SECTION[slug][1], db, S=s, DOCS=sec_docs, SEC=st.SECTION[slug])


@router.get("/doc/{doc_id}")
def doc_page(request: Request, doc_id: str, db: DB, user: Reader, print: int = 0):
    d = st.doc(doc_id)
    if not d:
        raise HTTPException(status_code=404)
    rv = st.reviews(db, doc_id)
    ap = st.approvals(db, doc_id)
    return page(request, "doc", user, d["section"], f"{d['id']} · {d['title']}", db, D=d, CUR=st.current_status(rv),
                TH=st.threads(rv), AP=ap, APS=st.approval_state(ap, d), ARCH=sorted(st.archived(doc_id)), PRINT=bool(print),
                N=st.item_count(d))


@router.get("/doc/{doc_id}/markdown")
def doc_md(doc_id: str, user: Reader):
    d = st.doc(doc_id)
    if not d:
        raise HTTPException(status_code=404)
    return PlainTextResponse(st.to_markdown(d), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'inline; filename="{doc_id}-rev{d["revision"]}.md"'})


@router.get("/doc/{doc_id}/compare")
def doc_compare(request: Request, doc_id: str, db: DB, user: Reader, a: str = "", b: str = ""):
    d = st.doc(doc_id)
    if not d:
        raise HTTPException(status_code=404)
    revs = st.archived(doc_id)
    revs[d["revision"]] = d
    keys = sorted(revs)
    a = a if a in revs else (keys[-2] if len(keys) > 1 else keys[0])
    b = b if b in revs else keys[-1]
    return page(request, "compare", user, d["section"], f"Compare {doc_id}", db, D=d, A=a, B=b, KEYS=keys,
                OLD=revs[a], CH=st.compare(revs[a], revs[b]))


@router.get("/search")
def search(request: Request, db: DB, user: Reader, q: str = ""):
    return page(request, "search", user, "", "Search Development Docs", db, Q=q, HITS=st.search(db, q))


@router.get("/how-to-update")
def how_to(request: Request, db: DB, user: Reader):
    return page(request, "howto", user, "", "How This Documentation Is Updated", db, HTML=Markup(st.md_to_html(st.procedure())))


def adsb(request: Request, db: DB, user: Reader):
    return page(request, "adsb", user, "adsb", "AD/SB Library", db, LIB=st.adsb(), S=st.summary(db),
                DOCS=[st.doc("MDC-ADSB-001"), st.doc("MDC-CMP-001")])


def manufacturers(request: Request, db: DB, user: Reader):
    return page(request, "manufacturers", user, "manufacturers", "Manufacturer Library", db, MF=st.manufacturers(), S=st.summary(db),
                DOCS=[st.doc("MDC-MFR-001")])


def revisions(request: Request, db: DB, user: Reader):
    return page(request, "revisions", user, "revisions", "Revision History", db, P=st.project(), DOCS=st.docs(),
                RV=st.reviews(db, limit=300), AP=st.approvals(db))


def approvals_page(request: Request, db: DB, user: Reader):
    return page(request, "approvals", user, "approvals", "Approval Register", db, S=st.summary(db))


# ---------------------------------------------------------------- posts (append-only)
@router.post("/review")
def post_review(request: Request, db: DB, user: Editor, target: Annotated[str, Form()], status: Annotated[str, Form()] = "",
                comment: Annotated[str, Form()] = "", kind: Annotated[str, Form()] = "feedback"):
    if not st.available(db):
        return back(request, BASE, "Review storage isn't set up yet.", "err")
    target = target.strip()
    m = re.fullmatch(r"([A-Z]+-[A-Z]+-\d{3})(?:-([A-Z]+)(?:-(\d{3}|R\d{2}))?)?", target)
    d = st.doc(m.group(1)) if m else None
    if not d:
        return back(request, BASE, "Unknown document or item.", "err")
    if m.group(3):
        tk = "item"
        if not any(it["id"] == target for _, it in st.items(d)) and not any(r["id"] == target for r in d.get("removed_items", [])):
            return back(request, f"{BASE}/doc/{d['id']}", f"No item {target}.", "err")
    elif m.group(2):
        tk = "section"
        if not any(s["key"] == m.group(2) for s in d["sections"]):
            return back(request, f"{BASE}/doc/{d['id']}", f"No section {target}.", "err")
    else:
        tk = "document"
    status = status if status in st.DEV_STATUSES else ""
    comment = (comment or "").strip()[:4000]
    kind = kind if kind in ("feedback", "proposed_change") else "feedback"
    if not status and not comment:
        return back(request, f"{BASE}/doc/{d['id']}#{target}", "Nothing to save: choose a status or write a comment.", "err")
    st.add_review(db, doc_id=d["id"], target=target, target_kind=tk, status=status, comment=comment, kind=kind,
                  revision=d["revision"], user_id=user.id, user_name=_name(user))
    return back(request, f"{BASE}/doc/{d['id']}#{target}", f"Saved review for {target}.")


@router.post("/approve")
def post_approval(request: Request, db: DB, user: Editor, doc_id: Annotated[str, Form()], decision: Annotated[str, Form()],
                  note: Annotated[str, Form()] = "", confirm: Annotated[str, Form()] = ""):
    d = st.doc(doc_id)
    if not d or not st.available(db):
        return back(request, BASE, "Unknown document.", "err")
    if user.role != "admin":
        return back(request, f"{BASE}/doc/{doc_id}", "Only the owner (admin account) can record a checklist approval.", "err")
    if decision not in ("Approved", "Approval withdrawn", "Changes requested"):
        return back(request, f"{BASE}/doc/{doc_id}", "Choose a decision.", "err")
    if decision == "Approved" and confirm != "yes":
        return back(request, f"{BASE}/doc/{doc_id}", "Tick the confirmation box to approve.", "err")
    st.add_approval(db, doc_id=doc_id, revision=d["revision"], decision=decision, note=(note or "").strip()[:2000],
                    user_id=user.id, user_name=_name(user))
    return back(request, f"{BASE}/doc/{doc_id}", f"{decision}: {doc_id} rev {d['revision']}. This does not authorize operational use.")

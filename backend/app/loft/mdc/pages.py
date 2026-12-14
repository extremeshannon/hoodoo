"""Maintenance Development Center pages (/loft/mdc).

Development and review documentation only. Reading needs the Forge view permission; recording review statuses and
feedback needs mfg.admin; recording a checklist approval needs an admin account. Nothing here touches the loft's
operational records (rigs, jump counts, inspections, holds) or SkyForge.
"""
from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from markupsafe import Markup
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge.north_actions import actor
from app.forge.router import reader
from app.loft.mdc import store as st
from app.loft.pages import back, render
from app.models import User

router = APIRouter(prefix="/loft/mdc", include_in_schema=False)
editor = actor("mfg.admin")
Reader = Annotated[User, Depends(reader)]
Editor = Annotated[User, Depends(editor)]
DB = Annotated[Session, Depends(get_db)]
BASE = "/loft/mdc"


def page(request: Request, tpl: str, user: User, sec: str, title: str, db: Session, **ctx) -> HTMLResponse:
    return render(request, f"mdc/{tpl}", "mdc", user, title=title, MDC_SECTIONS=st.SECTIONS, sec=sec, STATUSES=st.DEV_STATUSES,
                  TONE=st.STATUS_TONE, can_review=user.role in ("staff", "admin"), can_approve=user.role == "admin",
                  db_ready=st.available(db), **ctx)


def _name(u: User) -> str:
    return u.full_name or u.username or (u.email or "").split("@")[0]


FILES = st.CONTENT / "files"  # manufacturer manuals kept on the server only (not in the public repo; see .gitignore)


@router.get("/file/{name}")
def manual_file(name: str, user: Reader):
    """Login-gated copy of a manufacturer document, so inspectors have it at hand if the maker's link moves."""
    if not re.fullmatch(r"[A-Za-z0-9._-]+\.pdf", name):
        raise HTTPException(status_code=404)
    f = FILES / name
    if not f.is_file():
        raise HTTPException(status_code=404, detail="Copy not on this server yet; use the official link.")
    return FileResponse(f, media_type="application/pdf", headers={"Cache-Control": "private, max-age=3600"})


@router.get("")
def overview(request: Request, db: DB, user: Reader):
    s = st.summary(db)
    return page(request, "overview", user, "overview", "Maintenance Development Center", db, S=s, P=st.project(),
                LIB=st.adsb(), MF=st.manufacturers(), TODOS=st.todos(db), DOCS=s["docs"], ADD_READY=st.additions_ready(db))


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
    d = st.merged(d, st.additions(db, doc_id))
    rv = st.reviews(db, doc_id)
    ap = st.approvals(db, doc_id)
    return page(request, "doc", user, d["section"], f"{d['id']} · {d['title']}", db, D=d, CUR=st.fresh_status(rv, d),
                TH=st.threads(rv), AP=ap, APS=st.approval_state(ap, d), ARCH=sorted(st.archived(doc_id)), PRINT=bool(print),
                N=st.item_count(d), TODOS=st.todos(db, doc_id), ADD_READY=st.additions_ready(db))


@router.get("/doc/{doc_id}/markdown")
def doc_md(doc_id: str, db: DB, user: Reader):
    d = st.doc(doc_id)
    if not d:
        raise HTTPException(status_code=404)
    d = st.merged(d, st.additions(db, doc_id))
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
                RV=st.reviews(db, limit=300), AP=st.approvals(db), ADDS=[a for a in st.additions(db) if a["kind"] != "todo"])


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
    if d:
        d = st.merged(d, st.additions(db, d["id"]))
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


# ---------------------------------------------------------------- owner additions (append-only)
def _clean(v: str, n: int) -> str:
    return re.sub(r"\s+", " ", (v or "")).strip()[:n]


@router.post("/add/item")
def add_item(request: Request, db: DB, user: Editor, doc_id: Annotated[str, Form()], section_key: Annotated[str, Form()],
             text: Annotated[str, Form()], note: Annotated[str, Form()] = "", after_ref: Annotated[str, Form()] = ""):
    d = st.doc(doc_id)
    if not d or not st.additions_ready(db):
        return back(request, BASE, "Unknown document, or additions aren't set up yet.", "err")
    adds = st.additions(db, doc_id)
    md = st.merged(d, adds)
    text, note = _clean(text, 1000), (note or "").strip()[:2000]
    if not text:
        return back(request, f"{BASE}/doc/{doc_id}", "Write the checklist line first.", "err")
    sec = next((s for s in md["sections"] if s["key"] == section_key), None)
    if not sec:
        return back(request, f"{BASE}/doc/{doc_id}", "Unknown section.", "err")
    after = after_ref if any(it["id"] == after_ref for it in sec["items"]) else None
    ref = st.next_item_id(d, adds, section_key)
    st.add_addition(db, kind="item", ref=ref, doc_id=doc_id, section_key=section_key, after_ref=after, text_=text, note=note,
                    revision=d["revision"], user_id=user.id, user_name=_name(user))
    return back(request, f"{BASE}/doc/{doc_id}#{ref}", f"Added {ref}. It goes into the next revision as an owner-proposed addition.")


@router.post("/add/section")
def add_section(request: Request, db: DB, user: Editor, doc_id: Annotated[str, Form()], title: Annotated[str, Form()],
                first_item: Annotated[str, Form()] = ""):
    d = st.doc(doc_id)
    if not d or not st.additions_ready(db):
        return back(request, BASE, "Unknown document, or additions aren't set up yet.", "err")
    adds = st.additions(db, doc_id)
    title = _clean(title, 200)
    if not title:
        return back(request, f"{BASE}/doc/{doc_id}", "Give the new section a title.", "err")
    key = st.next_section_key(d, adds)
    if not key:
        return back(request, f"{BASE}/doc/{doc_id}", "This document has no section letters left.", "err")
    st.add_addition(db, kind="section", ref=f"{doc_id}-{key}", doc_id=doc_id, section_key=key, after_ref=None, text_=title, note="",
                    revision=d["revision"], user_id=user.id, user_name=_name(user))
    first = _clean(first_item, 1000)
    if first:
        adds = st.additions(db, doc_id)
        ref = st.next_item_id(d, adds, key)
        st.add_addition(db, kind="item", ref=ref, doc_id=doc_id, section_key=key, after_ref=None, text_=first, note="",
                        revision=d["revision"], user_id=user.id, user_name=_name(user))
    return back(request, f"{BASE}/doc/{doc_id}#{doc_id}-{key}", f"Added section {key}. {title}.")


@router.post("/add/todo")
def add_todo(request: Request, db: DB, user: Editor, text: Annotated[str, Form()], doc_id: Annotated[str, Form()] = "",
             note: Annotated[str, Form()] = "", back_to: Annotated[str, Form()] = ""):
    if not st.additions_ready(db):
        return back(request, BASE, "To-dos aren't set up yet.", "err")
    d = st.doc(doc_id) if doc_id else None
    text = _clean(text, 1000)
    url = f"{BASE}/doc/{d['id']}#todos" if d and back_to == "doc" else f"{BASE}#todos"
    if not text:
        return back(request, url, "Write the to-do first.", "err")
    ref = st.next_todo_ref(db)
    st.add_addition(db, kind="todo", ref=ref, doc_id=d["id"] if d else None, section_key=None, after_ref=None, text_=text,
                    note=(note or "").strip()[:2000], revision=d["revision"] if d else None, user_id=user.id, user_name=_name(user))
    return back(request, url, f"Added to-do {ref}.")


@router.post("/todo/status")
def todo_status(request: Request, db: DB, user: Editor, ref: Annotated[str, Form()], status: Annotated[str, Form()],
                back_to: Annotated[str, Form()] = ""):
    row = next((r for r in st.additions(db, kind="todo") if r["ref"] == ref), None)
    if not row or status not in ("Done", "Open"):
        return back(request, BASE, "Unknown to-do.", "err")
    st.add_review(db, doc_id=st.TODO_DOC, target=ref, target_kind="todo", status=status, comment="", kind="feedback",
                  revision="-", user_id=user.id, user_name=_name(user))
    url = f"{BASE}/doc/{row['doc_id']}#todos" if back_to == "doc" and row["doc_id"] else f"{BASE}#todos"
    return back(request, url, f"{ref} marked {status.lower()}.")

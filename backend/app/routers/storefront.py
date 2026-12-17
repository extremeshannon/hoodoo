"""Public storefront API: live page data, artwork uploads, and contact / quote / project intake.

Customers never need an account to send a message or a quote request. Orders still require sign-in
(``/api/orders``). Staff read and work the inquiries in Forge.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user_optional, oauth2_scheme, user_from_bearer_or_session
from app.models import User
from app.storefront import as_script, storefront_catalog, storefront_mfg
from app.storefront_models import StoreInquiry

router = APIRouter(tags=["storefront"])

NO_CACHE = {"Cache-Control": "no-cache, must-revalidate"}

# ---------------------------------------------------------------- live page data


@router.get("/js/catalog.js", include_in_schema=False)
def catalog_script(db: Session = Depends(get_db)) -> Response:
    return Response(as_script("HAK", storefront_catalog(db)), media_type="application/javascript", headers=NO_CACHE)


@router.get("/robots.txt", include_in_schema=False)
def robots() -> Response:
    from app.storefront_mode import cached

    closed = bool(cached().get("maintenance"))
    body = "User-agent: *\nDisallow: /\n" if closed else "User-agent: *\nDisallow: /forge\nDisallow: /api/\nDisallow: /portal\nDisallow: /checkout\n"
    return Response(body, media_type="text/plain", headers=NO_CACHE)


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    from app.shipping import _repo_root

    return FileResponse(_repo_root() / "img" / "logo.png", media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/js/mfg-data.js", include_in_schema=False)
def mfg_script(db: Session = Depends(get_db)) -> Response:
    return Response(as_script("HAK_MFG", storefront_mfg(db)), media_type="application/javascript", headers=NO_CACHE)


# ---------------------------------------------------------------- abuse limits

_WINDOW = 600.0
_hits: dict[str, deque[float]] = {}


def _client_ip(request: Request) -> str:
    # X-Real-IP is set by our nginx from the real connection. The first X-Forwarded-For entry is whatever the caller
    # sent, so a bot could change it on every request to get past the rate limits.
    real = request.headers.get("x-real-ip", "").strip()
    if real:
        return real
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[-1].strip() if fwd else "") or (request.client.host if request.client else "unknown")


def _limit(request: Request, bucket: str, limit: int) -> None:
    key = bucket + ":" + _client_ip(request)
    now = time.monotonic()
    q = _hits.setdefault(key, deque())
    while q and now - q[0] > _WINDOW:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a few minutes and try again.")
    q.append(now)


def reset_limits() -> None:
    _hits.clear()


# ---------------------------------------------------------------- uploads

UPLOAD_EXT = {".png", ".jpg", ".jpeg", ".pdf", ".ai", ".eps", ".svg", ".csv", ".dst", ".emb"}
UPLOAD_MAX = 25 * 1024 * 1024
_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")


def _upload_root() -> Path:
    from app.mfg.storage import storage_root

    root = storage_root(get_settings().mfg_storage_root) / "store-uploads"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_name(name: str) -> str:
    base = Path(name or "file").name
    base = re.sub(r"[^A-Za-z0-9._ -]+", "_", base).strip(" .") or "file"
    return base[:120]


class UploadOut(BaseModel):
    token: str
    name: str
    size: int
    type: str


@router.post("/api/store/uploads", response_model=UploadOut, status_code=201)
async def upload_file(request: Request, file: UploadFile = File(...)) -> UploadOut:
    _limit(request, "upload", 30)
    name = _safe_name(file.filename or "")
    ext = Path(name).suffix.lower()
    if ext not in UPLOAD_EXT:
        raise HTTPException(status_code=400, detail="That file type isn’t accepted. Use PNG, JPG, PDF, AI, EPS, SVG, CSV, DST or EMB.")
    token = secrets.token_hex(16)
    root = _upload_root()
    dest = root / token
    dest.mkdir()
    size = 0
    target = dest / name
    try:
        with target.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > UPLOAD_MAX:
                    raise HTTPException(status_code=413, detail="That file is over 25 MB.")
                out.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="That file is empty.")
    except HTTPException:
        target.unlink(missing_ok=True)
        dest.rmdir()
        raise
    meta = {"name": name, "size": size, "type": file.content_type or "", "uploaded": datetime.now(timezone.utc).isoformat()}
    (dest / ".meta.json").write_text(json.dumps(meta))
    return UploadOut(token=token, name=name, size=size, type=meta["type"])


def _resolve_upload(token: str) -> dict[str, Any] | None:
    if not _TOKEN_RE.fullmatch(token or ""):
        return None
    meta_path = _upload_root() / token / ".meta.json"
    if not meta_path.is_file():
        return None
    meta = json.loads(meta_path.read_text())
    return {"token": token, "name": meta["name"], "size": meta["size"], "type": meta.get("type", "")}


# ---------------------------------------------------------------- inquiries

KINDS = {"contact", "quote", "project"}
STATUSES = ("new", "reviewing", "replied", "closed", "spam")


class InquiryIn(BaseModel):
    kind: str = Field(..., max_length=20)
    name: str = Field(..., min_length=1, max_length=160)
    email: EmailStr
    phone: str | None = Field(None, max_length=40)
    organization: str | None = Field(None, max_length=160)
    topic: str | None = Field(None, max_length=80)
    message: str | None = Field(None, max_length=8000)
    details: dict[str, Any] = Field(default_factory=dict)
    attachments: list[str] = Field(default_factory=list, max_length=20)
    website: str | None = Field(None, max_length=200)  # honeypot: people never fill this in
    ft: str | None = Field(None, max_length=80)  # signed form time (spamguard.form_token), when the page sends one

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        if v not in KINDS:
            raise ValueError("kind must be contact, quote or project")
        return v

    @field_validator("details")
    @classmethod
    def _details_size(cls, v: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(v, default=str)) > 200_000:
            raise ValueError("details are too large")
        return v


class InquiryOut(BaseModel):
    reference: str
    kind: str
    status: str
    created_at: datetime


def _new_reference(db: Session) -> str:
    for _ in range(8):
        ref = "HAK-" + secrets.token_hex(3).upper()
        if not db.scalar(select(StoreInquiry.id).where(StoreInquiry.reference == ref)):
            return ref
    raise HTTPException(status_code=500, detail="Could not allocate a reference")


@router.post("/api/store/inquiries", response_model=InquiryOut, status_code=201)
def create_inquiry(
    body: InquiryIn,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_current_user_optional),
    idempotency_key: uuid.UUID | None = Header(default=None),
) -> InquiryOut:
    if body.website:
        # Bot filled the hidden field. Answer like a success so it learns nothing; store nothing.
        return InquiryOut(reference="HAK-" + secrets.token_hex(3).upper(), kind=body.kind, status="new", created_at=datetime.now(timezone.utc))
    payload = body.model_dump(mode="json", exclude={"website", "ft"})
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if idempotency_key is not None:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"store-inquiry:{idempotency_key}"})
        existing = db.scalar(select(StoreInquiry).where(StoreInquiry.submission_key == idempotency_key))
        if existing is not None:
            if existing.submission_hash != digest:
                raise HTTPException(status_code=409, detail="This submission key was already used for different details.")
            return InquiryOut(reference=existing.reference, kind=existing.kind, status=existing.status, created_at=existing.created_at)
    _limit(request, "inquiry", 6)
    files = []
    for token in body.attachments:
        meta = _resolve_upload(token)
        if meta is None:
            raise HTTPException(status_code=400, detail="An attached file is missing. Upload it again.")
        files.append(meta)
    from app import spamguard

    spam = spamguard.check({"name": body.name, "email": str(body.email), "organization": body.organization or "",
                            "topic": body.topic or "", "message": body.message or ""},
                           token=body.ft, own_domains=("hoodooak.com", "heres-hopin-it-opens.com"))
    row = StoreInquiry(
        reference=_new_reference(db), kind=body.kind, status="spam" if spam else "new",
        staff_note=f"Spam filter: {spam}" if spam else None,
        name=body.name.strip(), email=str(body.email).lower(), phone=(body.phone or "").strip() or None,
        organization=(body.organization or "").strip() or None, topic=(body.topic or "").strip() or None,
        message=(body.message or "").strip() or None, details=body.details, attachments=files,
        user_id=user.id if user else None, submission_key=idempotency_key, submission_hash=digest,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    from app.store_emails import queue_inquiry

    if not spam:
        queue_inquiry(background, inquiry_dict(row))
    return InquiryOut(reference=row.reference, kind=row.kind, status=row.status, created_at=row.created_at)


# ---------------------------------------------------------------- staff


def require_store_staff(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> User:
    user = user_from_bearer_or_session(db, token, request.scope.get("session") or {})
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if user.role not in ("staff", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff access required")
    return user


def inquiry_dict(r: StoreInquiry) -> dict[str, Any]:
    return {
        "id": str(r.id), "reference": r.reference, "kind": r.kind, "status": r.status, "name": r.name, "email": r.email,
        "phone": r.phone, "organization": r.organization, "topic": r.topic, "message": r.message, "details": r.details,
        "attachments": [{"token": a["token"], "name": a["name"], "size": a["size"]} for a in (r.attachments or [])],
        "staff_note": r.staff_note, "created_at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat(),
    }


@router.get("/api/store/inquiries")
def list_inquiries(
    db: Session = Depends(get_db), _: User = Depends(require_store_staff), status_filter: str | None = None, limit: int = 200
) -> dict[str, Any]:
    q = select(StoreInquiry).order_by(StoreInquiry.created_at.desc()).limit(max(1, min(limit, 500)))
    if status_filter in STATUSES:
        q = q.where(StoreInquiry.status == status_filter)
    rows = db.scalars(q).all()
    counts = dict(db.execute(select(StoreInquiry.status, func.count()).group_by(StoreInquiry.status)).all())
    return {"items": [inquiry_dict(r) for r in rows], "counts": {s: int(counts.get(s, 0)) for s in STATUSES}}


class InquiryPatch(BaseModel):
    status: str | None = None
    staff_note: str | None = Field(None, max_length=4000)


@router.patch("/api/store/inquiries/{inquiry_id}")
def patch_inquiry(inquiry_id: uuid.UUID, body: InquiryPatch, db: Session = Depends(get_db), _: User = Depends(require_store_staff)) -> dict[str, Any]:
    row = db.get(StoreInquiry, inquiry_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    if body.status is not None:
        if body.status not in STATUSES:
            raise HTTPException(status_code=400, detail="Unknown status")
        row.status = body.status
    if body.staff_note is not None:
        row.staff_note = body.staff_note.strip() or None
    db.commit()
    db.refresh(row)
    return inquiry_dict(row)


@router.get("/api/store/inquiries/{inquiry_id}/files/{token}")
def inquiry_file(inquiry_id: uuid.UUID, token: str, db: Session = Depends(get_db), _: User = Depends(require_store_staff)) -> FileResponse:
    row = db.get(StoreInquiry, inquiry_id)
    if row is None or not any(a.get("token") == token for a in (row.attachments or [])):
        raise HTTPException(status_code=404, detail="Not found")
    meta = _resolve_upload(token)
    if meta is None:
        raise HTTPException(status_code=404, detail="File is no longer stored")
    return FileResponse(_upload_root() / token / meta["name"], filename=meta["name"])


# ---------------------------------------------------------------- web orders (staff)

WEB_ORDER_STATUSES = [
    ("submitted", "Order received"), ("confirmed", "Confirmed & paid"), ("artwork", "Artwork approved"),
    ("in_production", "In production"), ("qc", "Quality check"), ("ready", "Ready / shipped"),
    ("completed", "Completed"), ("cancelled", "Cancelled"),
]


def web_order_dict(o) -> dict[str, Any]:
    ful = o.fulfillment if isinstance(o.fulfillment, dict) else {}
    dest = ful.get("destination") or {}
    return {
        "id": str(o.id), "number": "HAK-" + o.id.hex[:8].upper(), "status": o.status,
        "created_at": o.created_at.isoformat(),
        "customer": (o.user.full_name or o.user.email) if o.user else "", "email": o.user.email if o.user else "",
        "method": ful.get("method") or "pickup", "rate_label": ful.get("rate_label") or "", "quoted": bool(ful.get("quoted")),
        "address": ", ".join(str(dest.get(k) or "") for k in ("name", "line1", "line2", "city", "region", "postal", "country") if dest.get(k)),
        "phone": dest.get("phone") or "",
        "subtotal": f"{o.subtotal:.2f}", "shipping": f"{(o.shipping_amount or 0):.2f}", "total": f"{(o.total if o.total is not None else o.subtotal):.2f}",
        "note": o.customer_note or "",
        "tracking": ful.get("tracking") or {},
        "payment_status": getattr(o, "payment_status", None) or "unpaid", "payment_mode": getattr(o, "payment_mode", None),
        "payment_intent_id": getattr(o, "payment_intent_id", None),
        "amount_paid": f"{o.amount_paid:.2f}" if getattr(o, "amount_paid", None) is not None else None,
        "lines": [{"name": l.product_name_snapshot, "label": l.label_snapshot, "qty": l.quantity, "unit": f"{l.unit_price:.2f}", "total": f"{l.line_total:.2f}"} for l in o.lines],
    }


class WebOrderPatch(BaseModel):
    status: str
    carrier: str | None = Field(None, max_length=40)
    tracking: str | None = Field(None, max_length=80)
    notify: bool = True  # email the customer about the new status (when that status has an email turned on)


@router.patch("/api/store/orders/{order_id}")
def patch_web_order(order_id: uuid.UUID, body: WebOrderPatch, background: BackgroundTasks, db: Session = Depends(get_db), _: User = Depends(require_store_staff)) -> dict[str, Any]:
    from sqlalchemy.orm import selectinload

    from app.models import Order

    if body.status not in {k for k, _l in WEB_ORDER_STATUSES}:
        raise HTTPException(status_code=400, detail="Unknown status")
    o = db.scalar(select(Order).where(Order.id == order_id).options(selectinload(Order.user), selectinload(Order.lines)))
    if o is None:
        raise HTTPException(status_code=404, detail="Not found")
    changed = o.status != body.status
    o.status = body.status
    if body.tracking is not None or body.carrier is not None:
        ful = dict(o.fulfillment) if isinstance(o.fulfillment, dict) else {}
        num = " ".join((body.tracking or "").split())
        if num:
            from app.store_emails import tracking_url

            carrier = (body.carrier or "").strip()
            ful["tracking"] = {"carrier": carrier, "number": num, "url": tracking_url(carrier, num)}
        else:
            ful.pop("tracking", None)
        o.fulfillment = ful
    db.commit()
    db.refresh(o)
    out = web_order_dict(o)
    out["emailed"] = None
    if changed and body.notify and o.user:
        from app.store_emails import queue_order_status

        out["emailed"] = queue_order_status(background, o, o.status, o.user.email, o.user.full_name or "")
    return out


# ---------------------------------------------------------------- product images (public, in-store products only)


@router.get("/api/store/media/{version_id}", include_in_schema=False)
def store_media(version_id: uuid.UUID, db: Session = Depends(get_db)):
    from app.mfg.models import MfgFileVersion, MfgProductFile
    from app.routers.mfg import file_version_response
    from app.storefront_models import StoreListing

    version = db.get(MfgFileVersion, version_id)
    if version is None or not (version.original_filename or "").lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
        raise HTTPException(status_code=404, detail="Not found")
    listed = db.scalar(
        select(StoreListing.product_id)
        .join(MfgProductFile, MfgProductFile.product_id == StoreListing.product_id)
        .where(MfgProductFile.file_id == version.file_id, StoreListing.in_store.is_(True))
        .limit(1)
    )
    if listed is None:
        raise HTTPException(status_code=404, detail="Not found")
    resp = file_version_response(db, version_id)
    resp.headers["Cache-Control"] = "public, max-age=3600"
    if "content-disposition" in resp.headers:
        del resp.headers["content-disposition"]
    return resp

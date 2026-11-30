"""Scan lookup and labels. A code does not grant access by itself."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.mfg.inventory import _pdf
from app.mfg.models import MfgProduct
from app.mfg.scan_models import MfgIdentifier, MfgScanEvent

FORBIDDEN = {"price", "cost", "wage", "measurement"}


class ScanError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def assign_code(db: Session, payload: dict) -> MfgIdentifier:
    code = (payload.get("code") or "").strip().upper()
    if not code:
        raise ScanError("A code is required")
    if payload.get("symbology") not in {"code128", "qr", "upc", "ean"}:
        raise ScanError("Symbology is not configured")
    label = (payload.get("label") or "").strip()
    if any(word in label.lower() for word in FORBIDDEN):
        raise ScanError("That label cannot include sensitive information", 409)
    if db.scalar(select(MfgIdentifier).where(MfgIdentifier.code == code)) is not None:
        raise ScanError("That code is already assigned", 409)
    row = MfgIdentifier(code=code, symbology=payload["symbology"], record_type=payload.get("record_type") or "item", record_id=str(payload.get("record_id") or ""), label=label or code)
    db.add(row)
    db.commit()
    return row


def resolve_code(db: Session, code: str) -> dict:
    row = db.scalar(select(MfgIdentifier).where(MfgIdentifier.code == (code or "").strip().upper()))
    if row is None:
        raise ScanError("Code not found", 404)
    return {"code": row.code, "symbology": row.symbology, "record_type": row.record_type, "record_id": row.record_id, "label": row.label, "actions": ["open", "label"]}


def record_scan(db: Session, code: str, action: str, idempotency_key: str) -> MfgScanEvent:
    existing = db.scalar(select(MfgScanEvent).where(MfgScanEvent.idempotency_key == idempotency_key))
    if existing is not None:
        return existing
    found = db.scalar(select(MfgIdentifier).where(MfgIdentifier.code == code.strip().upper()))
    if found is None:
        raise ScanError("Code not found", 404)
    row = MfgScanEvent(idempotency_key=idempotency_key, identifier_id=found.id, action=action or "open")
    db.add(row)
    db.commit()
    return row


def label_pdf(db: Session, code: str) -> bytes:
    found = resolve_code(db, code)
    return _pdf([found["label"], found["code"], found["symbology"]])


def label_zpl(db: Session, code: str) -> str:
    found = resolve_code(db, code)
    safe = found["label"].replace("^", " ")
    return f"^XA\n^FO40,40^A0N,28,28^FD{safe}^FS\n^FO40,90^BCN,80,Y,N,N^FD{found['code']}^FS\n^XZ\n"


def search_records(db: Session, query: str) -> dict:
    text = (query or "").strip()
    if len(text) < 2:
        return {"results": []}
    like = f"%{text.upper()}%"
    codes = list(db.scalars(select(MfgIdentifier).where(or_(MfgIdentifier.code.like(like), MfgIdentifier.label.ilike(f"%{text}%"))).limit(20)).all())
    products = list(db.scalars(select(MfgProduct).where(or_(MfgProduct.code.ilike(f"%{text}%"), MfgProduct.name.ilike(f"%{text}%"))).limit(20)).all())
    return {
        "results": [{"type": "identifier", "code": row.code, "label": row.label} for row in codes] + [{"type": "product", "code": row.code, "name": row.name} for row in products]
    }

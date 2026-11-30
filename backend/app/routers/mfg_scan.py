"""Shop-floor scan and labels. The code is looked up only after authorization."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.scan import ScanError, assign_code, label_pdf, label_zpl, record_scan, resolve_code, search_records
from app.models import User

router = APIRouter(prefix="/mfg/scan", tags=["manufacturing-scan"])


class CodeIn(BaseModel):
    code: str
    symbology: str = "code128"
    record_type: str = "item"
    record_id: str
    label: str


class EventIn(BaseModel):
    code: str
    action: str = "open"
    idempotency_key: str


def _http(exc: ScanError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("")
def get_scan(code: str, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        return resolve_code(db, code)
    except ScanError as exc:
        raise _http(exc) from exc


@router.get("/search")
def get_search(q: str = "", db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.view"))):
    return search_records(db, q)


@router.post("/codes", status_code=201)
def post_code(body: CodeIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = assign_code(db, body.model_dump())
    except ScanError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "code": row.code}


@router.post("/events", status_code=201)
def post_event(body: EventIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        row = record_scan(db, body.code, body.action, body.idempotency_key)
    except ScanError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "action": row.action}


@router.get("/labels/{code}.pdf")
def get_pdf(code: str, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        payload = label_pdf(db, code)
    except ScanError as exc:
        raise _http(exc) from exc
    return Response(content=payload, media_type="application/pdf")


@router.get("/labels/{code}.zpl")
def get_zpl(code: str, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.inventory"))):
    try:
        payload = label_zpl(db, code)
    except ScanError as exc:
        raise _http(exc) from exc
    return PlainTextResponse(payload, media_type="text/plain")

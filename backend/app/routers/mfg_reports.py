"""Operational reports. External delivery is refused."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.mfg.deps import require_mfg
from app.mfg.reports import ReportError, create_job, inventory_report, run_job, sales_csv, sales_report, save_report
from app.models import User

router = APIRouter(prefix="/mfg/reports", tags=["manufacturing-reports"])


class SalesQuery(BaseModel):
    start: str
    end: str
    customer_id: UUID | None = None
    timezone: str = "America/Anchorage"


class SaveIn(BaseModel):
    name: str
    filters: dict = {}


class JobIn(BaseModel):
    name: str
    delivery: str | None = "none"


def _http(exc: ReportError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/sales")
def post_sales(body: SalesQuery, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    try:
        return sales_report(db, body.start, body.end, body.customer_id, body.timezone)
    except ReportError as exc:
        raise _http(exc) from exc


@router.post("/sales.csv")
def post_sales_csv(body: SalesQuery, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    return PlainTextResponse(sales_csv(db, body.start, body.end, body.customer_id), media_type="text/csv")


@router.get("/inventory")
def get_inventory(db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    return inventory_report(db)


@router.post("/saved", status_code=201)
def post_saved(body: SaveIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.costs"))):
    row = save_report(db, body.name, body.filters)
    return {"id": row.id, "name": row.name}


@router.post("/jobs", status_code=201)
def post_job(body: JobIn, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    try:
        row = create_job(db, body.name, body.delivery)
    except ReportError as exc:
        raise _http(exc) from exc
    return {"id": row.id, "enabled": row.enabled, "delivery": row.delivery}


@router.post("/jobs/{job_id}/run")
def post_run(job_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_mfg("mfg.admin"))):
    try:
        return run_job(db, job_id)
    except ReportError as exc:
        raise _http(exc) from exc

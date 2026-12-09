"""JSON stubs consumed by North `forge.js` until live services match reference shapes."""

from __future__ import annotations

import random

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge import north_adapters_p002 as p002
from app.forge import north_adapters_p003 as p003

router = APIRouter(tags=["forge-north-api-stubs"])


@router.get("/api/monitor")
def api_monitor():
    """Dashboard gauge poll (reference: random live-ish values every 2s)."""
    return {
        "cpu": random.randint(18, 40),
        "ram": random.randint(58, 68),
        "disk": 41,
        "up": round(random.uniform(30, 70), 0),
        "down": round(random.uniform(6, 18), 0),
    }


@router.get("/api/orders")
def api_orders(db: Session = Depends(get_db)):
    return p002.api_orders_list(db)


@router.get("/api/orders/{order_no}")
def api_order(order_no: str, db: Session = Depends(get_db)):
    row = p002.api_order_detail(db, order_no)
    if row is None:
        raise HTTPException(status_code=404, detail="not in mock")
    return row


@router.get("/api/approvals")
def api_approvals():
    return p002.api_approvals_list()


@router.post("/api/approvals/{approval_id}/{decision}")
def api_approval_decision(approval_id: str, decision: str):
    """Stub until proof revision workflow is wired (reference: approve | changes)."""
    return {"id": approval_id, "decision": decision, "ok": decision in ("approve", "changes")}


@router.get("/api/production/board")
def api_production_board():
    return p003.api_board()


@router.get("/api/work-orders/{wo_no}")
def api_work_order(wo_no: str, db: Session = Depends(get_db)):
    return p003.api_work_order(wo_no, db)


@router.post("/api/work-orders/{wo_no}/{action}")
def api_work_order_action(wo_no: str, action: str):
    return {"wo": wo_no, "action": action, "ok": True}


@router.get("/api/finished-goods")
def api_finished_goods():
    return p003.api_finished_goods()
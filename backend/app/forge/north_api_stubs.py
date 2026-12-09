"""JSON stubs consumed by North `forge.js` until live services match reference shapes."""

from __future__ import annotations

import random

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge import north_adapters_p002 as p002
from app.forge import north_adapters_p003 as p003
from app.forge import north_adapters_p004 as p004
from app.forge import north_adapters_p005 as p005
from app.forge import north_adapters_p007 as p007
from app.forge import north_adapters_p009 as p009
from app.forge import north_adapters_p010 as p010
from app.forge import north_adapters_p011 as p011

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


@router.get("/api/inventory")
def api_inventory_list():
    return p004.api_inventory()


@router.get("/api/inventory/items/{sku}")
def api_inventory_item(sku: str):
    return p004.api_inventory_item(sku)


@router.get("/api/purchase-orders")
def api_purchase_orders():
    return p004.api_purchase_orders()


@router.get("/api/rolls")
def api_rolls():
    return p004.api_rolls()


@router.get("/api/stock-movements")
def api_stock_movements():
    return p004.api_stock_movements()


@router.get("/api/customers")
def api_customers():
    return p005.api_customers_list()


@router.get("/api/customers/{cid}")
def api_customer(cid: str):
    return p005.api_customer_detail(cid)


@router.post("/api/customers/{cid}/communications")
async def api_customer_communication(cid: str, request: Request):
    body = await request.json()
    return {"ok": True, "customer": cid, **body}


@router.get("/api/equipment")
def api_equipment():
    return p007.api_equipment_list()


@router.get("/api/quality/defects")
def api_quality_defects():
    return p007.api_defects_list()


@router.post("/api/documents/{name}/{decision}")
def api_document_decision(name: str, decision: str):
    return {"doc": name, "decision": decision, "ok": True}


@router.get("/api/monitor")
def api_monitor_feed():
    return p009.api_monitor_feed()


@router.get("/api/agents")
def api_agents():
    return p009.api_agents_list()


@router.post("/api/jobs/{name}/{action}")
def api_job_action(name: str, action: str):
    return p009.api_job_action(name, action)


@router.post("/api/invoices/{iid}/payments")
async def api_invoice_payment(iid: str, request: Request):
    body = await request.json()
    return await p010.api_record_payment(iid, body)


@router.post("/api/reports/run")
async def api_reports_run(request: Request):
    body = await request.json()
    return p011.api_run_report(body)
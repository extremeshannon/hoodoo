"""JSON stubs consumed by North `forge.js` until live services match reference shapes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge import north_adapters_p002 as p002
from app.forge import north_adapters_p003 as p003
from app.forge import north_adapters_p004 as p004
from app.forge import north_adapters_p005 as p005
from app.forge import north_adapters_p007 as p007
from app.forge import north_adapters_p009 as p009

from app.forge.router import reader

# Staff only. These feeds expose customer, inventory and production data; without this dependency they
# were readable by anyone on the internet.
router = APIRouter(tags=["forge-north-api-stubs"], dependencies=[Depends(reader)])


@router.get("/api/orders")
def api_orders(db: Session = Depends(get_db)):
    return p002.api_orders_list(db)


@router.get("/api/orders/{order_no}")
def api_order(order_no: str, db: Session = Depends(get_db)):
    row = p002.api_order_detail(db, order_no)  # noqa: SLF001
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return row


@router.get("/api/approvals")
def api_approvals(db: Session = Depends(get_db)):
    return p002.api_approvals_list(db)


@router.get("/api/production/board")
def api_production_board(db: Session = Depends(get_db)):
    return p003.api_board(db)


@router.get("/api/work-orders/{wo_no}")
def api_work_order(wo_no: str, db: Session = Depends(get_db)):
    return p003.api_work_order(wo_no, db)


@router.get("/api/finished-goods")
def api_finished_goods():
    return p003.api_finished_goods()


@router.get("/api/inventory")
def api_inventory_list(db: Session = Depends(get_db)):
    return p004.api_inventory(db)


@router.get("/api/inventory/items/{sku}")
def api_inventory_item(sku: str, db: Session = Depends(get_db)):
    return p004.api_inventory_item(sku, db)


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
def api_customers(db: Session = Depends(get_db)):
    return p005.api_customers_list(db)


@router.get("/api/customers/{cid}")
def api_customer(cid: str, db: Session = Depends(get_db)):
    return p005.api_customer_detail(db, cid)


@router.get("/api/equipment")
def api_equipment(db: Session = Depends(get_db)):
    return p007.api_equipment_list(db)


@router.get("/api/quality/defects")
def api_quality_defects():
    return p007.api_defects_list()


@router.get("/api/agents")
def api_agents():
    return p009.api_agents_list()

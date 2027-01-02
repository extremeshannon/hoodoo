"""Choices for North write forms, read from the database and from the services' own allowed values."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def _label(value: str) -> str:
    return value.replace("_", " ").title()


def options(db: Session, *kinds: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "customers" in kinds:
        from app.mfg.business_models import MfgCustomer

        out["FORM_CUSTOMERS"] = [
            (str(r.id), r.name)
            for r in db.scalars(select(MfgCustomer).where(MfgCustomer.active.is_(True)).order_by(MfgCustomer.name)).all()
        ]
        from app.mfg.terms import OPTIONS

        out["FORM_TERMS"] = OPTIONS
        out["FORM_CUSTOMER_KINDS"] = [(k, _label(k)) for k in ("business", "individual", "wholesale", "retail")]
    if "products" in kinds:
        from app.mfg.models import MfgProduct, MfgProductCategory
        from app.mfg.products import FULFILLMENT_TYPES, PRODUCT_TYPES

        rows = db.scalars(select(MfgProduct).where(MfgProduct.status != "archived").order_by(MfgProduct.code)).all()
        # In Work products can still be picked, but come last and say so.
        out["FORM_PRODUCTS"] = [(str(r.id), f"{r.code} — {r.name}") for r in rows if r.organization_stage != "in_work"] + [
            (str(r.id), f"{r.code} — {r.name} (In Work)") for r in rows if r.organization_stage == "in_work"
        ]
        out["FORM_CATEGORIES"] = [
            (str(r.id), r.name) for r in db.scalars(select(MfgProductCategory).order_by(MfgProductCategory.name)).all()
        ]
        out["FORM_PRODUCT_TYPES"] = [(k, _label(k)) for k in sorted(PRODUCT_TYPES)]
        out["FORM_FULFILLMENT_TYPES"] = [(k, _label(k)) for k in sorted(FULFILLMENT_TYPES)]
    if "orders" in kinds:
        from app.mfg.sales_models import MfgSalesOrder

        out["FORM_ORDERS"] = [
            (r.number, r.number)
            for r in db.scalars(
                select(MfgSalesOrder).where(MfgSalesOrder.status != "cancelled").order_by(MfgSalesOrder.number.desc())
            ).all()
        ]
    if "invoices" in kinds:
        from app.mfg.sales_models import MfgInvoice, MfgPaymentAllocation

        paid = dict(
            db.execute(
                select(MfgPaymentAllocation.invoice_id, func.sum(MfgPaymentAllocation.amount)).group_by(MfgPaymentAllocation.invoice_id)
            ).all()
        )
        rows = []
        for r in db.scalars(select(MfgInvoice).where(MfgInvoice.status == "issued").order_by(MfgInvoice.number.desc())).all():
            balance = Decimal(r.total) - Decimal(paid.get(r.id) or 0)
            if balance > 0:
                rows.append((r.number, f"{r.number} — balance ${balance:,.2f}"))
        out["FORM_OPEN_INVOICES"] = rows
    if "payments" in kinds:
        from app.mfg.sales import CARD_BRANDS, METHOD_LABELS
        from app.mfg.terms import shop_date

        today = shop_date()
        out["FORM_METHODS"] = list(METHOD_LABELS.items())
        out["FORM_CARD_BRANDS"] = [(b, b) for b in CARD_BRANDS]
        out["FORM_TODAY"] = today.isoformat()
        out["FORM_YEAR_START"] = today.replace(month=1, day=1).isoformat()
    if "production" in kinds:
        out["FORM_ORIGINS"] = [(k, _label(k)) for k in ("replenishment", "prototype", "sample", "rework")]
    if "quotes" in kinds:
        from app.mfg.sales import LINE_KINDS

        out["FORM_LINE_KINDS"] = [(k, _label(k)) for k in sorted(LINE_KINDS)]
    if "equipment_edit" in kinds:
        from app.mfg.equipment import CATEGORIES
        from app.mfg.equipment_media import STATUSES

        out["FORM_EQ_CATEGORIES"] = [(k, _label(k).replace("3D", "3D")) for k in sorted(CATEGORIES)]
        out["FORM_EQ_STATUSES"] = [(k, _label(k)) for k in STATUSES]
    if "equipment" in kinds:
        from app.mfg.equipment_models import MfgEquipment

        out["FORM_EQUIPMENT"] = [(r.code, f"{r.code} — {r.name}") for r in db.scalars(select(MfgEquipment).order_by(MfgEquipment.code)).all()]
    if "defects" in kinds:
        from app.mfg.work_orders import NC_DISPOSITIONS

        out["FORM_DISPOSITIONS"] = [(k, _label(k)) for k in sorted(NC_DISPOSITIONS)]
    return out


def work_order_moves(status: str) -> list[tuple[str, str]]:
    """Next statuses the work-order service allows from this one."""
    from app.mfg.work_orders import TRANSITIONS

    # The usual next step comes first (it gets the primary button); detours and cancel follow.
    order = ["awaiting_approval", "ready", "in_progress", "awaiting_inspection", "completed", "closed", "awaiting_materials", "on_hold", "rework", "cancelled"]
    allowed = TRANSITIONS.get(status, set())
    return [(s, _label(s)) for s in order if s in allowed]

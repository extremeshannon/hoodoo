"""Bill of materials costing. Unknown costs stay unknown. Retail prices are not written."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgInventoryItem
from app.mfg.costing_models import MfgBom, MfgBomLine, MfgBomRevision, MfgCostSnapshot, MfgLaborRate
from app.mfg.inventory import balances
from app.mfg.models import MfgProduct, MfgProductRetailLink, MfgUnit
from app.models import Product

CENT = Decimal("0.0001")


class CostingError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _qty(value) -> Decimal:
    return Decimal(str(value))


def list_boms(db: Session, product_id) -> list[dict]:
    if db.get(MfgProduct, product_id) is None:
        raise CostingError("Product not found", 404)
    rows = []
    for bom in db.scalars(select(MfgBom).where(MfgBom.product_id == product_id).order_by(MfgBom.name)).all():
        revision = db.scalar(select(MfgBomRevision).where(MfgBomRevision.bom_id == bom.id).order_by(MfgBomRevision.revision.desc()))
        lines = []
        if revision is not None:
            for line in db.scalars(select(MfgBomLine).where(MfgBomLine.revision_id == revision.id)).all():
                lines.append({"id": line.id, "description": line.description, "quantity": str(line.quantity), "role": line.role})
        rows.append({"id": bom.id, "name": bom.name, "revision": None if revision is None else revision.revision, "status": None if revision is None else revision.status, "lines": lines})
    return rows


def create_bom(db: Session, payload: dict) -> MfgBom:
    if db.get(MfgProduct, payload.get("product_id")) is None:
        raise CostingError("Product not found", 404)
    row = MfgBom(product_id=payload["product_id"], name=(payload.get("name") or "Bill of materials").strip())
    db.add(row)
    db.flush()
    db.add(MfgBomRevision(bom_id=row.id, revision=1, status="draft"))
    db.commit()
    return row


def _draft(db: Session, bom_id) -> MfgBomRevision:
    row = db.scalar(select(MfgBomRevision).where(MfgBomRevision.bom_id == bom_id, MfgBomRevision.status == "draft"))
    if row is None:
        raise CostingError("No draft BOM revision", 409)
    return row


def _walk(db: Session, product_id, stack: set) -> None:
    if product_id in stack:
        raise CostingError("That component would create a circular bill of materials", 409)
    stack.add(product_id)
    boms = list(db.scalars(select(MfgBom).where(MfgBom.product_id == product_id)).all())
    for bom in boms:
        revision = db.scalar(select(MfgBomRevision).where(MfgBomRevision.bom_id == bom.id).order_by(MfgBomRevision.revision.desc()))
        if revision is None:
            continue
        for line in db.scalars(select(MfgBomLine).where(MfgBomLine.revision_id == revision.id)).all():
            if line.component_product_id:
                _walk(db, line.component_product_id, stack)
    stack.remove(product_id)


def add_line(db: Session, bom_id, payload: dict) -> MfgBomLine:
    bom = db.get(MfgBom, bom_id)
    if bom is None:
        raise CostingError("BOM not found", 404)
    revision = _draft(db, bom.id)
    item_id = payload.get("inventory_item_id")
    component_id = payload.get("component_product_id")
    if bool(item_id) == bool(component_id):
        raise CostingError("A line needs a material or a subassembly, not both")
    unit = db.scalar(select(MfgUnit).where(MfgUnit.code == (payload.get("unit") or "ea")))
    if unit is None:
        raise CostingError("Unit is not configured", 404)
    if component_id:
        _walk(db, component_id, {bom.product_id})
    row = MfgBomLine(
        revision_id=revision.id,
        component_product_id=component_id,
        inventory_item_id=item_id,
        description=(payload.get("description") or "").strip(),
        quantity=_qty(payload.get("quantity")),
        unit_id=unit.id,
        waste_rate=_qty(payload.get("waste_rate") or 0),
        optional=bool(payload.get("optional")),
        role=payload.get("role") or "material",
    )
    if not row.description or row.quantity <= 0:
        raise CostingError("A line needs a description and a quantity")
    db.add(row)
    db.commit()
    return row


def create_labor_rate(db: Session, payload: dict) -> MfgLaborRate:
    rate = None if payload.get("hourly_rate") in (None, "") else _qty(payload["hourly_rate"])
    row = MfgLaborRate(code=(payload.get("code") or "").strip().upper(), name=(payload.get("name") or "").strip(), hourly_rate=rate)
    db.add(row)
    db.commit()
    return row


def calculate(db: Session, bom_id, batch_qty, labor_rate_id, labor_minutes, setup_minutes) -> MfgCostSnapshot:
    bom = db.get(MfgBom, bom_id)
    if bom is None:
        raise CostingError("BOM not found", 404)
    revision = db.scalar(select(MfgBomRevision).where(MfgBomRevision.bom_id == bom.id).order_by(MfgBomRevision.revision.desc()))
    lines = list(db.scalars(select(MfgBomLine).where(MfgBomLine.revision_id == revision.id, MfgBomLine.optional.is_(False))).all())
    batch = _qty(batch_qty)
    if batch <= 0:
        raise CostingError("Batch quantity must be greater than zero")
    missing = []
    material = Decimal("0")
    material_known = True
    for line in lines:
        needed = (_qty(line.quantity) * (Decimal("1") + _qty(line.waste_rate))) * batch
        if line.inventory_item_id:
            item = db.get(MfgInventoryItem, line.inventory_item_id)
            if item is None or not item.avg_cost_known or item.avg_unit_cost is None:
                material_known = False
                missing.append(line.description)
            else:
                material += needed * Decimal(item.avg_unit_cost)
        else:
            material_known = False
            missing.append(line.description + " subassembly")
    rate = db.get(MfgLaborRate, labor_rate_id) if labor_rate_id else None
    labor_known = rate is not None and rate.hourly_rate is not None
    labor = Decimal("0")
    setup = Decimal("0")
    if labor_known:
        labor = (Decimal(rate.hourly_rate) * _qty(labor_minutes) / Decimal("60"))
        setup = (Decimal(rate.hourly_rate) * _qty(setup_minutes) / Decimal("60"))
    else:
        missing.append("labor rate")
    known = material_known and labor_known
    total = material + labor + setup if known else None
    unit = (total / batch) if total is not None else None
    snapshot = MfgCostSnapshot(
        product_id=bom.product_id,
        bom_revision_id=revision.id,
        batch_qty=batch,
        material_cost=None if not material_known else material.quantize(CENT, rounding=ROUND_HALF_UP),
        labor_cost=None if not labor_known else labor.quantize(CENT, rounding=ROUND_HALF_UP),
        setup_cost=None if not labor_known else setup.quantize(CENT, rounding=ROUND_HALF_UP),
        unit_cost=None if unit is None else unit.quantize(CENT, rounding=ROUND_HALF_UP),
        cost_state="known" if known else "unknown",
        missing=", ".join(missing) or None,
    )
    db.add(snapshot)
    db.commit()
    return snapshot


def availability(db: Session, bom_id, batch_qty) -> dict:
    bom = db.get(MfgBom, bom_id)
    revision = db.scalar(select(MfgBomRevision).where(MfgBomRevision.bom_id == bom.id).order_by(MfgBomRevision.revision.desc()))
    lines = list(db.scalars(select(MfgBomLine).where(MfgBomLine.revision_id == revision.id, MfgBomLine.optional.is_(False))).all())
    batch = _qty(batch_qty)
    requirements: dict = {}
    for line in lines:
        if not line.inventory_item_id:
            continue
        needed = ((_qty(line.quantity) * (Decimal("1") + _qty(line.waste_rate))) * batch).quantize(Decimal("0.000001"))
        requirements[line.inventory_item_id] = requirements.get(line.inventory_item_id, Decimal("0")) + needed
    rows = []
    buildable = None
    for item_id, needed in requirements.items():
        item = db.get(MfgInventoryItem, item_id)
        total = balances(db, item_id)
        available = Decimal(total["available"])
        per = needed / batch
        possible = None if per <= 0 else (available / per).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        if item.owner_customer_id:
            possible = Decimal("0")
        if possible is not None:
            buildable = possible if buildable is None else min(buildable, possible)
        rows.append({"item_id": item_id, "needed": str(needed), "available": total["available"], "incoming": total["incoming"], "shortage": str(max(Decimal("0"), needed - available))})
    return {"lines": rows, "maximum_buildable": None if buildable is None else str(buildable), "customer_owned_excluded": True}


def price_preview(db: Session, product_id, unit_cost, price, markup) -> dict:
    product = db.get(MfgProduct, product_id)
    if product is None:
        raise CostingError("Product not found", 404)
    link = db.scalar(select(MfgProductRetailLink).where(MfgProductRetailLink.product_id == product.id))
    shop = None if link is None else db.get(Product, link.retail_product_id)
    retail_before = None if shop is None else shop.base_price
    result = {"retail_price_changed": False, "unit_cost_state": "unknown" if unit_cost in (None, "") else "known"}
    if unit_cost in (None, ""):
        result.update({"markup": None, "gross_margin": None, "gross_profit": None})
    else:
        cost = _qty(unit_cost)
        selling = _qty(price) if price not in (None, "") else (cost * (Decimal("1") + _qty(markup or 0)))
        profit = selling - cost
        result.update({
            "selling_price": str(selling.quantize(Decimal("0.01"))),
            "gross_profit": str(profit.quantize(Decimal("0.01"))),
            "markup": None if cost == 0 else str((profit / cost).quantize(Decimal("0.0001"))),
            "gross_margin": None if selling == 0 else str((profit / selling).quantize(Decimal("0.0001"))),
        })
    if shop is not None:
        result["retail_price_changed"] = shop.base_price != retail_before
    return result

"""Special prices for a customer (say, $125 a set for a reseller), filled in on that customer's quote lines.

A price fits a line when the line picks its product, or when the line's description has every word of the price's item
("UPC gauntlets" fits "UPC gauntlets - black trim (set)"). The most specific one wins. A typed price always wins.
The quote page does the same match in the browser: keep fin_quote.html in step with `words` and `find`.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import DateTime, ForeignKey, Numeric, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base
from app.mfg.business_models import MfgCustomer
from app.mfg.models import MfgProduct

UNITS = (("set", "Set"), ("each", "Each"), ("pair", "Pair"), ("yard", "Yard"), ("hour", "Hour"))


class MfgCustomerPrice(Base):
    __tablename__ = "mfg_customer_prices"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_customers.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"))
    item: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="each")
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def words(text: str | None) -> set[str]:
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", (text or "").lower())}


def prices(db: Session, customer_id) -> list[MfgCustomerPrice]:
    return list(db.scalars(select(MfgCustomerPrice).where(MfgCustomerPrice.customer_id == customer_id).order_by(MfgCustomerPrice.item)).all())


def find(db: Session, customer_id, description: str | None, product_id=None) -> MfgCustomerPrice | None:
    have, best, score = words(description), None, 0
    for row in prices(db, customer_id):
        need = words(row.item)
        fits = len(need) if need and need <= have else 0
        if product_id and row.product_id == product_id:
            fits += 1000
        if fits > score:
            best, score = row, fits
    return best


def save(db: Session, customer_id, *, item: str, unit_price: str, unit: str = "each", product_id=None, user_id=None) -> MfgCustomerPrice:
    """Adds a price, or changes it when the customer already has one for this item."""
    if db.get(MfgCustomer, customer_id) is None:
        raise ValueError("Customer not found")
    product = db.get(MfgProduct, product_id) if product_id else None
    item = " ".join((item or "").replace("|", "/").split())[:255] or (product.name if product else "")
    if not words(item):
        raise ValueError("Enter the item this price is for")
    try:
        price = Decimal(str(unit_price).replace("$", "").replace(",", "").strip())
    except InvalidOperation:
        raise ValueError("Enter the price as a number") from None
    if not price.is_finite() or price < 0 or price >= 10**10 or price != price.quantize(Decimal("0.01")):
        raise ValueError("Enter a price in dollars and cents")
    if unit not in dict(UNITS):
        raise ValueError("Pick a unit from the list")
    row = db.scalar(select(MfgCustomerPrice).where(MfgCustomerPrice.customer_id == customer_id, func.lower(MfgCustomerPrice.item) == item.lower()))
    if row is None:
        row = MfgCustomerPrice(customer_id=customer_id, item=item)
        db.add(row)
    row.item, row.unit_price, row.unit, row.product_id = item, price, unit, product.id if product else None
    row.updated_by, row.updated_at = user_id, datetime.now(timezone.utc)
    db.commit()
    return row


def remove(db: Session, customer_id, price_id) -> str:
    row = db.get(MfgCustomerPrice, price_id)
    if row is None or row.customer_id != customer_id:
        raise ValueError("That price was already removed")
    item = row.item
    db.delete(row)
    db.commit()
    return item


def for_page(db: Session, customer_id) -> list[dict]:
    codes = {p.id: p.code for p in db.scalars(select(MfgProduct)).all()}
    return [{"id": str(r.id), "item": r.item, "price": f"{r.unit_price:.2f}", "unit": r.unit, "product_id": str(r.product_id or ""),
             "product": codes.get(r.product_id, ""), "updated": r.updated_at} for r in prices(db, customer_id)]

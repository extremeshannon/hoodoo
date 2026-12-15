"""Document numbers (Q-000001, INV-000001, WO-000001...)."""

from __future__ import annotations

from sqlalchemy import Integer, func, select
from sqlalchemy.orm import Session


def next_number(db: Session, column, prefix: str, start: int = 1) -> str:
    """One past the highest existing PREFIX-nnnnnn.

    Counting rows reused a number as soon as any row was removed, or when rows with another number
    format existed, and the unique constraint then refused the insert.
    """
    pattern = f"^{prefix}-([0-9]+)$"
    top = db.scalar(select(func.max(func.cast(func.substring(column, pattern), Integer))).where(column.op("~")(pattern)))
    return f"{prefix}-{max(int(top or 0) + 1, start):06d}"

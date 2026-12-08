"""AI spend tracking and budget thresholds (Forge Command Phase 5)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.models import ForgeAiUsageEntry

SCHEMA = "forge.ai_budget.v1"
DEFAULT_MONTHLY_USD = "200.00"


def record_usage(
    db: Session,
    *,
    provider: str,
    application: str,
    model: str | None = None,
    assignment_key: str | None = None,
    workstation: str | None = None,
    source: str = "owner_entered",
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    total_tokens: int | None = None,
    cost_usd: str | None = None,
    detail: dict[str, Any] | None = None,
) -> ForgeAiUsageEntry:
    row = ForgeAiUsageEntry(
        id=uuid4(),
        provider=provider.strip()[:40],
        application=application.strip()[:40],
        model=(model or "")[:80] or None,
        assignment_key=(assignment_key or "")[:80] or None,
        workstation=(workstation or "")[:40] or None,
        source=source[:20],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        detail=detail or {},
        recorded_at=datetime.now(UTC),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _month_start(moment: datetime) -> datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def snapshot(db: Session, *, monthly_budget_usd: str = DEFAULT_MONTHLY_USD) -> dict[str, Any]:
    now = datetime.now(UTC)
    start = _month_start(now)
    rows = list(
        db.scalars(
            select(ForgeAiUsageEntry)
            .where(ForgeAiUsageEntry.recorded_at >= start)
            .order_by(ForgeAiUsageEntry.recorded_at.desc())
            .limit(200)
        ).all()
    )
    spent = 0.0
    for row in rows:
        if row.cost_usd:
            try:
                spent += float(row.cost_usd)
            except ValueError:
                continue
    try:
        budget = float(monthly_budget_usd)
    except ValueError:
        budget = float(DEFAULT_MONTHLY_USD)
    measured = 0.0
    estimated = 0.0
    unavailable_rows = 0
    for row in rows:
        if row.cost_usd:
            try:
                measured += float(row.cost_usd)
                continue
            except ValueError:
                pass
        if row.total_tokens or row.input_tokens or row.output_tokens:
            estimated += 0.0
            unavailable_rows += 1
            continue
        unavailable_rows += 1
    spent = measured
    ratio = spent / budget if budget > 0 else 0.0
    state = "ok"
    if ratio >= 1.0:
        state = "over_budget"
    elif ratio >= 0.85:
        state = "warning"
    elif not rows:
        state = "not_reported"
    reporting = {
        "measured_usd": f"{measured:.2f}",
        "estimated_usd": None,
        "unavailable_entry_count": unavailable_rows,
        "note": "Measured from owner-entered or recorded cost_usd only; token-only rows are not auto-priced.",
    }
    if not rows:
        reporting["state"] = "unavailable"
    elif measured > 0:
        reporting["state"] = "measured"
    elif unavailable_rows:
        reporting["state"] = "partial_unavailable"
    else:
        reporting["state"] = "unavailable"
    return {
        "schema": SCHEMA,
        "period_start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "monthly_budget_usd": f"{budget:.2f}",
        "spent_usd": f"{spent:.2f}",
        "utilization_ratio": round(ratio, 4),
        "state": state,
        "reporting": reporting,
        "recent_entries": [_entry(row) for row in rows[:25]],
    }


def _entry(row: ForgeAiUsageEntry) -> dict[str, Any]:
    return {
        "provider": row.provider,
        "application": row.application,
        "model": row.model,
        "assignment_key": row.assignment_key,
        "workstation": row.workstation,
        "cost_usd": row.cost_usd,
        "total_tokens": row.total_tokens,
        "recorded_at": row.recorded_at.isoformat().replace("+00:00", "Z"),
    }


def compact(data: dict[str, Any]) -> dict[str, Any]:
    reporting = data.get("reporting") or {}
    rstate = reporting.get("state")
    spent = data.get("spent_usd")
    cost_available = rstate in {"measured", "partial_unavailable"}
    if rstate == "unavailable" and spent in {None, "0.00", "0"}:
        spent_display = None
    else:
        spent_display = spent
    return {
        "state": data.get("state", "not_reported"),
        "spent_usd": spent,
        "spent_display": spent_display,
        "cost_available": cost_available,
        "monthly_budget_usd": data.get("monthly_budget_usd"),
        "utilization_ratio": data.get("utilization_ratio"),
    }
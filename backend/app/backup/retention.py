"""Backup generations. A newer verified backup is required before an older one can be removed."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Generation:
    recovery_point: str
    when: datetime
    verified: bool


def protected_points(generations: list[Generation]) -> set[str]:
    verified = sorted((item for item in generations if item.verified), key=lambda item: item.when)
    if not verified:
        return {item.recovery_point for item in generations}
    daily = verified[-7:]
    weekly = [item for item in verified if item.when.weekday() == 6][-4:]
    monthly: list[Generation] = []
    seen: set[tuple[int, int]] = set()
    for item in reversed(verified):
        key = (item.when.year, item.when.month)
        if key in seen:
            continue
        seen.add(key)
        monthly.append(item)
        if len(monthly) == 3:
            break
    keep = {item.recovery_point for item in [*daily, *weekly, *monthly]}
    newest = verified[-1].when
    for item in generations:
        if not item.verified or item.when >= newest:
            keep.add(item.recovery_point)
    return keep


def removable_points(generations: list[Generation]) -> set[str]:
    keep = protected_points(generations)
    verified = [item for item in generations if item.verified]
    if len(verified) < 2:
        return set()
    newest = max(item.when for item in verified)
    return {
        item.recovery_point
        for item in verified
        if item.recovery_point not in keep and item.when < newest
    }

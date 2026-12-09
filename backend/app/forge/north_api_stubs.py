"""JSON stubs consumed by North `forge.js` until live services match reference shapes."""

from __future__ import annotations

import random

from fastapi import APIRouter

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
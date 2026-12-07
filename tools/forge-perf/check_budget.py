#!/usr/bin/env python3
"""Fail when a measure.js result file exceeds the Forge performance budget.

usage: check_budget.py results.json
Budgets apply per page and viewport (cold load, authenticated).
"""
import json
import sys

SETTLED_MS = 3000       # navigation until network idle (includes a 500 ms idle floor)
API_SLOWEST_MS = 1000   # slowest single API call on a page
API_CALLS = 12          # API requests made by one page load
MFG_SCRIPTS = 4         # eagerly loaded manufacturing scripts
OVERRIDES = {"Products (forge)": {"API_CALLS": 12}}

rows = json.load(open(sys.argv[1]))
bad = []
for row in rows:
    cold = row["cold"]
    name = f"{row['viewport']} {row['page']}"
    if cold["settledMs"] > SETTLED_MS:
        bad.append(f"{name}: settled {cold['settledMs']} ms > {SETTLED_MS}")
    if cold["apiSlowestMs"] > API_SLOWEST_MS:
        bad.append(f"{name}: slowest API {cold['apiSlowestMs']} ms ({cold['apiSlowest']}) > {API_SLOWEST_MS}")
    limit = OVERRIDES.get(row["page"], {}).get("API_CALLS", API_CALLS)
    if cold["apiCalls"] > limit:
        bad.append(f"{name}: {cold['apiCalls']} API calls > {limit}")
    if row["page"].startswith("Mfg ") or row["page"] == "Manufacturing dashboard":
        if cold["jsCount"] > MFG_SCRIPTS + 2:  # section script plus its lazy dependencies
            bad.append(f"{name}: {cold['jsCount']} scripts loaded")
print("\n".join(bad) if bad else f"within budget ({len(rows)} measurements)")
sys.exit(1 if bad else 0)

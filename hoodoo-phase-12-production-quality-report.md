# Hoodoo Phase 12 — production and quality

Recorded 30 November 2026. Not deployed.

## Implemented

- Work centers can be created. None are seeded, and a new center starts as not configured.
- Work orders have a fixed lifecycle. Skipping to completed is rejected. Completion requires the latest inspection to be a pass.
- A failed inspection opens a nonconformance. A blank tolerance stays blank. It is not invented.
- Material reservation and issue post ledger transactions. Scheduling a status change does not consume material.
- Labor without an hourly rate is unknown and is not stored as zero. A known rate records the calculated cost.
- Accepted finished goods post once. A second output call is marked duplicate and does not increase on-hand quantity.
- The traveler PDF says it does not approve a manufacturing release.
- Shop variant inventory is not changed.

## Tests

`tests/test_mfg_production.py` covers the lifecycle, issue, unknown labor, failed inspection, single output, and shop inventory.

## Limitations

There is no drag-and-drop calendar, no seeded shop schedule, and no claim of optimized scheduling. Decoration file pinning uses the existing file library rather than a new artwork pipeline. Browser automation was not run.

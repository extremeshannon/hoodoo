# Hoodoo Phase 14 — operational reporting

Recorded 30 November 2026. Not deployed. This is not an accounting system.

## Implemented

- Sales totals use issued invoices inside a date window. The default reporting timezone is America/Anchorage. A range with no invoices reports 0.00 and a count of 0.
- Inventory value adds only Hoodoo-owned items with a known average cost. Customer-owned stock is counted separately and excluded. An item with quantity and an unknown cost increments the unknown count and is not added as zero.
- Saved filters can be stored. A scheduled job defaults to disabled and delivery none. Asking for email delivery returns 409. Running a disabled job does not deliver anything.
- Sales totals export as CSV.

## Tests

`tests/test_mfg_reports.py`.

## Limitations

There are no charts, no materialized views, and no measured benchmark numbers. Equipment utilization is not reported because operating-time data is not recorded. Browser automation was not run.

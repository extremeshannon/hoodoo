# Hoodoo Phase 15 — shop floor, barcodes, and labels

Recorded 30 November 2026. Not deployed.

## Implemented

- Identifiers can be assigned as Code 128, QR, UPC, or EAN. A code cannot be assigned twice.
- A label is rejected when the visible text contains a cost, price, wage, or measurement.
- Looking up a code requires a manufacturing permission. A customer token receives 404. An unknown code receives 404. The lookup does not change on-hand quantity.
- Repeating a scan event with the same idempotency key returns the original event.
- Labels are available as PDF and as ZPL text. No printer model is assumed.
- The shop-floor page has a large code field and a lookup button for typed codes and keyboard-wedge scanners.
- Search can find a product code or an identifier. It does not return costs.

## Tests

`tests/test_mfg_scan.py`.

## Not tested here

Camera scanning, Bluetooth scanners, iPhone and Android devices, and thermal printers were not available. A manual checklist is in `hoodoo-manual-acceptance-test-checklist.md`. Offline posting of inventory transactions is intentionally not implemented. The page shows the connection error instead of saving a stock change locally.

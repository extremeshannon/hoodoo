# Hoodoo Phase 13 — shipping, fulfillment, and returns

Recorded 30 November 2026. Not deployed.

## Implemented

- A fulfillment cannot exceed the sales-order line quantity. Repeating the same idempotency key does not post stock twice.
- Shipping a stocked line posts `sales_fulfillment`. A pickup stays unposted until pickup is confirmed.
- Shipping rates are manual. A zone with no rate, including an unconfigured Alaska zone, returns not configured. No lower-48 price is substituted.
- The label route returns a PDF and `X-Carrier-Billed: false`. No carrier API is called.
- A return cannot be restocked before inspection. Restock posts a customer return. `refund_processed` stays false. No live refund runs.
- Shop variant inventory is not changed.

## Tests

`tests/test_mfg_fulfillment.py`.

## Limitations

There is no USPS, UPS, FedEx, Shippo, or EasyPost account. Tracking events are stored only when a user or test posts them. Browser automation was not run.

# Hoodoo Phase 7 — customers, quotes, invoices, and payments

Recorded 30 November 2026. Commit is on `cursor/phases-6-10`. Not deployed.

## Implemented

- Customer contacts, billing and shipping addresses, and tax exemptions. A customer does not need a website login.
- Quotes with revisions. Older revision prices stay as they were. Price breaks apply only when the quantity reaches the configured break. Quotes are not emailed.
- Accepted quotes convert to sales orders once. A stocked manufacturing item is reserved through the Phase 6 ledger. Shop inventory is not reserved and was unchanged in the test.
- Invoices support standard, deposit, partial, progress, final, credit, and refund kinds. Issued invoices cannot be edited. A void is the correction path. Invoicing more than the remaining order quantity is rejected.
- Tax is calculated only when a jurisdiction rule or an active exemption exists. A missing rule blocks issuing. Nothing assumes Alaska sales are tax-free.
- Payments can be recorded as cash, check, card, debit, ACH, external, store credit, or other. Card numbers and security codes are rejected. Allocations cannot exceed the payment or the invoice balance.
- The webhook verifier checks an HMAC signature and records an event id once. No Stripe secret is configured, so the live endpoint returns 503 until a secret is provided. `live_payments_enabled` remains false.
- The customer portal is disabled. When enabled in a test, a contact sees only that customer's quotes.
- CSV invoice export and a downloadable invoice PDF.

## Tests

Full disposable suite: 22 passed. The sales test covers revision history, one-time conversion, reservation, partial invoicing, duplicate quantity rejection, 10 percent tax rounding, payment allocation, card-number rejection, webhook signature and replay, portal isolation, and unchanged shop inventory.

## Limitations

Browser testing of the sales screen was not run. There is no general ledger, no live card capture, and no automatic quote delivery. Deposit and final invoices are separate documents so a deposit payment is not also a line payment unless it is allocated.

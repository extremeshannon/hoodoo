# Security review for phases 11–15

Reviewed 30 November 2026 from the automated tests and the code on `cursor/phases-11-15`. This is not a penetration test.

## What the tests showed

- A customer token receives 404 from commerce, production, fulfillment, reports, and scan.
- Wholesale price lookup returns 404 for a customer who has not been approved.
- Checkout ignores a client-submitted price and rejects card and debit methods.
- A checkout idempotency key cannot reserve the same stock twice. A second reservation that would oversell is rejected.
- A cart hold does not post a ledger transaction.
- A fulfillment idempotency key cannot deduct stock twice. Pickup does not deduct until confirmation.
- A return cannot restock before inspection, and it does not process a refund.
- Scan lookup and a repeated scan event do not change on-hand quantity.
- A label whose text says "cost" is rejected. The ZPL result does not include a price.
- Report jobs cannot be created with email delivery.
- Shop `base_price` and variant inventory were compared before and after the commerce, production, and fulfillment tests.

## What stays as it was

- Issued invoices remain immutable except for void.
- The payment webhook still requires a signature. The secret is unset in production, so the route stays unavailable.
- There is no column for a card number or security code.
- Public storefront activation is refused in code, not only hidden in the page.
- Dropbox path rules from earlier phases were not re-tested.

## Not covered

No separate CSRF, XSS, or SQL-injection suite was added. Queries use the database toolkit and bound parameters. The shop-floor page inserts text with `textContent`. SVG upload sanitization was not part of these phases. Rate limiting was not added. Cached offline manufacturing data was not implemented, so there is no device cache to clear beyond the normal logout.

# Hoodoo Phase 11 — online store and checkout

Recorded 30 November 2026. Not deployed. The public storefront stays off.

## Implemented

- A manufacturing product can have one draft listing with a retail price and a wholesale price stored on the listing. Creating or publishing a listing does not write shop `base_price` or shop inventory.
- Publishing requires an explicit approval and a completed checklist. A published listing is still hidden while the public storefront flag is off.
- The activate route always returns 409. Existing shop catalog behavior is unchanged.
- Promotions support percent, fixed amount, and free shipping. Non-stacking codes are rejected. Expired and over-limit codes are rejected. The preview does not consume a use; checkout does.
- Server-side pricing ignores a client-submitted price. Wholesale prices return 404 to a customer who is not approved for wholesale.
- A cart hold records intent and does not reserve inventory. Checkout reserves stocked manufacturing inventory once. The same idempotency key returns the original session. A second reservation that would oversell returns 409.
- Card and debit checkout return 409 because live payments are off. Order confirmation email is written to the test sink and is not sent.
- The staff Store page states that the public catalog is not activated.

## Tests

`tests/test_mfg_commerce.py` covers the checklist, closed storefront, wholesale isolation, stacking, ignored client price, cart hold, idempotent checkout, oversell, and unchanged shop prices and inventory.

## Limitations

The existing staff-gated shop, cart, and flat shipping quotes were left in place. There is no new public product page, guest checkout, or Stripe call. No Stripe credentials are configured. Browser automation was not run. Alaska carrier rates are still the existing configured flat quotes, not live carrier rates.

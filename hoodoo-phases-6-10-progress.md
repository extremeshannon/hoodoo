# Phases 6–10 progress

Branch: `cursor/phases-6-10`, deployed from `cursor/staff-only-shop-and-configurator` at `61db9e8`. Production schema is `c0a7e4f16b91`. Backup generation before the deploy: `HAK-20261130T123812`, verified.

| Feature | Status |
| --- | --- |
| Phase 6 ledger, balances, locations, lots, conversions | Tested |
| Phase 6 purchasing, receiving, reorder, counts | Tested |
| Phase 6 retail stock policy without copying shop quantities | Tested |
| Phase 6 receipt uses the purchase-order price when the receipt omits unit cost | Tested |
| Phase 6 browser pass | Not started |
| Phase 6 deployment | Deployed |
| Phase 7 quotes, orders, invoices, payments, portal gate | Tested |
| Phase 7 live card capture | Blocked. No payment credentials. Mock webhook only. |
| Phase 8 equipment, settings, instructions, routes, traveler | Tested |
| Phase 9 BOM, circular check, batch cost, availability, price preview | Tested |
| Phase 10 configurator records, pricing, designs, measurements, publish gate | Tested |
| Phase 10 GLB viewer and public publishing | Blocked. No garment assets. Publishing returns 409. |
| Phase 10 browser pass | Not started. Public manufacturing URL redirects to login. |
| Cross-module disposable chain | Tested |
| Integration report, deployment plan, owner checklist | Written. Deployed 30 November 2026 after backup `HAK-20261130T123812`. |
| Migrations | `e6c4a1b82d50`, `f7d8b2c41e60`, `a8e5c3d14f70`, `b9f6d4e25a80`, `c0a7e4f16b91` |

Full disposable suite: 26 passed. Browser automation was not run.

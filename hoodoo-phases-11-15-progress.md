# Phases 11–15 progress

Deployed 30 November 2026 from `2cab8f2` on the production checkout. Production Alembic is `b5f2c7a81d64`. The public storefront, live payments, carrier billing, and outbound email stay off.

| Feature | Status |
| --- | --- |
| Phase 11 listings, promotions, checkout reservations, closed storefront | Tested |
| Phase 11 live cards and public publishing | Blocked. No payment credentials. Activation returns 409. |
| Phase 11 browser pass | Not started |
| Phase 12 work orders, inspection, labor, single finished-goods posting | Tested |
| Phase 12 scheduling optimizer | Not implemented. Manual status changes only. |
| Phase 13 fulfillment, manual rates, pickup, returns | Tested |
| Phase 13 live labels | Blocked. No carrier credentials. |
| Phase 14 sales, inventory valuation, disabled scheduled delivery | Tested |
| Phase 15 identifiers, scan lookup, PDF and ZPL labels | Tested |
| Phase 15 camera, Bluetooth, and thermal printer | Not tested. No hardware in this session. |
| Migrations | `d1b8e3c47f20`, `e2c9f4d58a31`, `f3d0a5e69b42`, `a4e1b6f70c53`, `b5f2c7a81d64` |
| Full suite after Phase 15 | 31 passed |

Pre-deploy recovery generation `HAK-20261130T152053` is verified for the database, website, configuration, and manufacturing archives. Earlier generation `HAK-20261130T123812` remains verified. `HAK-20261130T124956` is still database-only. Offline recovery-key copies are still unconfirmed. Fingerprint `1b2154d6bc1182a6`.

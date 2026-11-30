# Phases 11–15 progress

Branch: `cursor/phases-11-15`. Worktree: `/home/ubuntu/projects/hoodoo-p11`. Production was not restarted for these phases. Production schema remains `c0a7e4f16b91`.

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

Database backup `HAK-20261130T124956` succeeded and is not yet verified because the website and manufacturing archives for that generation are not uploaded. Earlier generation `HAK-20261130T123812` remains verified. Offline recovery-key copies are still unconfirmed. Fingerprint `1b2154d6bc1182a6`.

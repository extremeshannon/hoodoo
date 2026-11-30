# Hoodoo Phase 6 — inventory, purchasing, and receiving

Recorded 30 November 2026. This phase is committed on `cursor/phases-6-10`. It is not deployed. `hoodoo_api` and `hoodoo_db` were not recreated.

## Baseline verification

Production at the start of this assignment was Alembic `d5a1e8c04b27`, commit `24f2f70`. Shop products 17, manufacturing products 17, retail links 17, manufacturing variants 15, checklist rows 969, materials 0, thread colors 0. Dropbox manufacturing and backup connections both have an account label. The manufacturing root is `/Apps/Hoodoo`.

A new backup generation `HAK-20261130T112854` was uploaded and verified: database 2,122,063 bytes, website 201,529,387 bytes, configuration 61,483 bytes, manufacturing archive 10,283 bytes. The database archive was decrypted, the checksum matched, and it was restored into an isolated PostgreSQL database. The restore contained revision `d5a1e8c04b27` and the same 17/17/17/15/969 counts. The plaintext dump and the isolated database were then removed. Offline recovery-key copies remain an outstanding owner task. The fingerprint to confirm is `1b2154d6bc1182a6`.

## What was implemented

- One inventory item record can point at a material variant, a thread variant, or a manufacturing variant.
- Append-only ledger with opening balances, receipts, transfers, reservations, consumption, returns, damage, scrap, waste, and cycle-count corrections. Posted rows cannot be updated or deleted.
- On hand, reserved, available, incoming, damaged, and quarantined balances. Incoming purchase orders are not available.
- Weighted average cost. A missing cost stays unknown and is not stored as zero. Customer-owned stock is excluded from Hoodoo valuation.
- Locations can be facilities, buildings, rooms, departments, racks, shelves, cabinets, bins, or workstations. No shop locations were invented.
- Lots and physical units, including a split that keeps quantity and unit cost.
- Item-specific unit conversions. A roll is not assumed to contain a yardage.
- Purchase orders through draft, approval, ordered, partial receipt, received, closed, and cancelled. PDFs download. Nothing is transmitted.
- Receipts post only accepted quantity to on-hand stock. Damaged quantity is damaged stock. Rejected quantity does not increase on-hand stock. Repeating the same receipt key does not post twice. Over-receipt requires an explicit flag.
- Reorder rules create draft purchase orders only.
- Cycle counts can be blind. Approval posts a ledger correction.
- Existing shop products keep source `retail`. Changing the source policy does not change shop inventory quantities.

## Tests

`tests/test_mfg_inventory.py` plus the existing suite: 21 passed on disposable Postgres `127.0.0.1:5437`. Covered customer denial, conversion requirement, idempotent posting, transfer, negative reservation, concurrent reservations, partial receipt, duplicate receipt, quarantine, physical split, customer ownership, cycle count, draft reorder, cost redaction, ledger immutability, and unchanged shop inventory.

## Limitations

The inventory screens show the dashboard, item balances, and purchasing recommendations. They do not yet provide every filter, card layout, and CSV control listed in the global UI standard. Browser automation against these screens was not run in this phase. There is no general ledger. Freight allocation is operational, not an accounting close. No production inventory was entered.

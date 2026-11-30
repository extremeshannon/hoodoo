# Phases 6–10 deployment plan

Prepared 30 November 2026. This plan is not authorization to deploy.

## Current production

- Git: `24f2f70` on `cursor/staff-only-shop-and-configurator`.
- Alembic: `d5a1e8c04b27`.
- Containers: `hoodoo_api`, `hoodoo_db`. Do not recreate `hoodoo_db`.
- The API bind-mounts the production working tree. Deploying means checking out the approved revision in that tree and recreating `hoodoo_api`. That recreate is not authorized now.

## Revision to deploy, when authorized

Branch `cursor/phases-6-10`.

- `319afcf` Phase 6
- `e3f4591` Phase 7
- `eeba76a` Phase 8
- `4174919` Phase 9
- `8a780fb` Phase 10
- The closeout commit that contains this plan

Migration order on an empty or restored database:

1. `e6c4a1b82d50`
2. `f7d8b2c41e60`
3. `a8e5c3d14f70`
4. `b9f6d4e25a80`
5. `c0a7e4f16b91`

The API lifespan runs `alembic upgrade head` on startup. Recreating the API against the production database would apply these revisions. Do that only after the backup below succeeds and the owner has approved it.

## Dependencies and configuration

No new Python package is required for these phases. No compose or nginx change is required. No new volume is required.

Leave these off:

- `mfg_sales_settings.portal_enabled` stays false.
- `mfg_sales_settings.live_payments_enabled` stays false.
- Configurator `published` stays false, and the publish route keeps returning 409.
- `HOODOO_PAYMENT_WEBHOOK_SECRET` stays unset until a real webhook secret is provided. The route then stays 503.

Do not add Stripe keys, tax rates, locations, materials, or garment files as part of the deploy.

## Storage and backup

Disk at planning time had about 24 GB free. Take a new backup generation with `ops/run-hoodoo-backup.sh` for database, website, configuration, and manufacturing, then verify. Confirm the verify row is true before touching the API. Keep the prior generation `HAK-20261130T112854`.

## Order

1. Owner authorizes the deploy in writing.
2. Confirm the production working tree has no unrelated edits that would be overwritten. Embroidery, screen-print, and 3D files in the production tree are not part of this branch.
3. Run and verify a fresh backup.
4. Restore that database archive into an isolated Postgres and upgrade that copy through `c0a7e4f16b91`. Confirm the 17 shop products, prices, and inventory counts match the backup.
5. Put the approved git revision on the production checkout without discarding unrelated dirty files. A separate worktree checkout plus a controlled copy is safer than resetting the dirty tree.
6. Recreate only `hoodoo_api` so the new code and migrations load. Do not recreate `hoodoo_db`. Do not edit nginx.
7. Confirm Alembic is `c0a7e4f16b91`, anonymous health is still the staff gate, a staff session can open manufacturing, and shop product prices and inventory counts match the pre-deploy snapshot.
8. Leave portal, live payments, and configurator publishing off.

## Health checks

- API container is running.
- `alembic_version` is `c0a7e4f16b91`.
- Staff manufacturing page loads.
- A customer token receives 404 from `/api/mfg/inventory/items` and `/api/mfg/configurator`.
- Shop catalog still requires staff, and the 17 product prices and inventories match the snapshot.
- No purchase order, invoice, or quote was emailed.

## Acceptance tests

Use disposable records in production only if the owner accepts test data there. Otherwise repeat `tests/test_mfg_phase_chain.py` against a restored copy. Confirm a receipt without a unit cost posts the purchase-order price, a second receipt with the same idempotency key does not double inventory, and publishing a configurator returns 409.

## Rollback

If the API has not been recreated, do nothing to production. If the migration has been applied, restore the pre-deploy database backup into a new database and redeploy git `24f2f70`. Do not run a downgrade on the populated production database. Ledger, invoice, and approved-revision triggers are not designed to be reversed by deleting rows.

## Feature flags and owner configuration

See `hoodoo-owner-configuration-checklist.md`. Tax rules, opening counts, locations, labor rates, and garment assets are configuration, not part of this deploy.

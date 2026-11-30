# Deployment plan for phases 11–15

Prepared 30 November 2026. This is not authorization to deploy.

## Production baseline

- Checkout `b702a10` on `cursor/staff-only-shop-and-configurator`.
- Alembic `c0a7e4f16b91`.
- Do not recreate `hoodoo_db`.
- Preserve uncommitted embroidery, screen-print, and 3D files.

## Code to deploy, when authorized

Branch `cursor/phases-11-15`.

- `4bec95b` empty-ledger display
- `e77e7ce` Phase 11
- `94e37bb` Phase 12
- `75cc28c` Phase 13
- `15b6164` Phase 14
- `d2e8b78` Phase 15
- The closeout commit that contains this plan

Migration order after the current production revision:

1. `d1b8e3c47f20`
2. `e2c9f4d58a31`
3. `f3d0a5e69b42`
4. `a4e1b6f70c53`
5. `b5f2c7a81d64`

The API lifespan runs `alembic upgrade head` when the container starts. Recreating `hoodoo_api` against the production database applies these revisions. Do that only after a verified backup and a written authorization.

## Staged activation

Deploy the code and migrations first. Leave these off:

- `mfg_store_settings.public_storefront` stays false. The activate route returns 409.
- `live_payments_enabled` stays false.
- Report jobs stay disabled and delivery stays `none`.
- Shipping labels stay on the mock provider and `carrier_billed` stays false.
- Email stays in the sink.

Turn on the public store, live cards, carrier billing, and customer email only as separate later changes.

## Dependencies

No new Python package and no nginx or compose change is required. No Stripe, shipping, or SMTP variable is set. Do not invent one.

## Backup

Take a new generation and verify database, website, configuration, and manufacturing archives before recreating the API. `HAK-20261130T124956` is only a database archive. Use `HAK-20261130T123812` or a newer verified generation as the rollback point.

## Order

1. Owner authorizes the deploy.
2. Confirm shop prices and the 229 units of shop inventory.
3. Verify a fresh backup.
4. Restore that database archive into an isolated Postgres and upgrade it through `b5f2c7a81d64`. Confirm the shop figures match.
5. Put the branch on the production checkout without discarding unrelated dirty files.
6. Recreate only `hoodoo_api`.
7. Confirm Alembic is `b5f2c7a81d64`, anonymous health is still the staff gate, and shop prices and inventory match the snapshot.
8. Leave public store, live payments, carrier billing, and email off.

## Health checks

- Staff manufacturing page loads.
- A customer token receives 404 from `/api/mfg/commerce/catalog` and `/api/mfg/scan`.
- `/api/mfg/commerce/activate` returns 409.
- `/api/mfg/fulfillment/rates/alaska` is not configured unless the owner entered a rate.
- Shop variant inventory still sums to the pre-deploy total.

## Rollback

If the API was not recreated, do nothing. If the migrations ran, restore the pre-deploy backup into a new database and redeploy `b702a10`. Do not run a downgrade on the populated production database.

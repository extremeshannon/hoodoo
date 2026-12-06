# Cursor handoff for the consolidated Hoodoo Forge release

## Approval and remaining dependencies

Shannon's production authorization is still required. Apply the existing [owner decision sheet](../RC_OWNER_DECISIONS.md) for visual scope and record which items are accepted or deferred. Cursor remains paused until handed the work. Claude owns the garment construction, sizing and grading, fit and materials. None of that work gates internal registration once identity is confirmed. It does gate the applicable manufacturing checklist, release and first garment's 18-shirt acceptance.

## Repository and boundaries

- Repository `https://github.com/extremeshannon/hoodoo.git`, local candidate `/home/ubuntu/projects/hoodoo-audit-fixes`, branch `codex/apparel-registry`.
- Candidate application commit `94d355e2743709d23ae5b268bda9f756ff016e09`. The subsequent handoff commit adds these delivery documents. Prior checkpoint `dbbf0b083f95415cdb852ca26d000a1de20de831`. Corrective release evidence baseline `33d6eeb`.
- Running production code `1c491b8b302e022df86ae5a46a4283a1d3117c69` in clean `/home/ubuntu/projects/hoodoo`, on `cursor/staff-only-shop-and-configurator`. The running `hoodoo_api` bind mounts this worktree and its Alembic directory. Last recorded Cursor code deployment `15e64d74`, with `1c491b8` recording the deployment. API started December 6, 2026, 00:05:14 UTC.
- `git ls-remote --heads origin` rechecked the Cursor refs. The staff branch remains `794a7f4`, an ancestor of the live checkout. No tracked concurrent change was observed on the deployment line. Recheck immediately before release. Preserve both worktrees.
- Candidate is local. The incremental Git bundle accompanying the handoff requires the production baseline commit. Use `git bundle verify <bundle>` and fetch `refs/heads/codex/apparel-registry` into a review branch. Compare it with the exact running commit before any checkout in the mounted directory.

## Catalog and software scope

The [intake ledger](../apparel/apparel_intake_reconciliation_R003.csv) accounts for all 39 intake records. One new master is confirmed. Thirty-two candidates retain `CLASSIFICATION_REQUIRED` under Claude's current handoff. The remaining records are one neckline variant, one unidentified file, one working asset and three planned or historical concepts. The variant references `INTAKE-APP-0001` as its candidate parent. Neither provisional evidence nor possible similarity to an existing jersey or hoodie is enough to create a second master. Keep every source file and intake reference.

The [legacy catalog reconciliation](../apparel/legacy_catalog_R001.json) accounts for all 14 existing manufacturing records with existing UUIDs, retail links, aliases and Dropbox folder IDs. The staged classification keeps UPC under PWR/GNT with UDC/SNM and retains UPC, UPC-CFG and UPC-ORANGE as lookup aliases. The original variant SKU and all legacy codes are unchanged. Beanies are HAT/BNE and also appear in the narrower Apparel development view. Camera Jacket and Freefly Jacket use SKY/JKT. The catalog mapping uses the garment described by the existing workspace; optional fit, sizes, colorway and equipment compatibility remain unset unless independently verified. No new SKU, customer offer or storefront listing was generated.

The allocator ran the original confirmed shirt before the 14 sorted legacy rows. All 15 staging identities replayed with the same UUID and timestamp. A second intake using an already assigned UUID or alias returned 409. All 15 appeared in the general In Development library and eight in Apparel. The shirt appeared with open requirements and manufacturing release returned 409. Its three original development artifacts retained the exact filenames, hashes and restricted download permissions.

Apply production reconciliation only after the release is authorized and the database migration is verified. Read the [manifest contract](../APPAREL_MANIFEST_CONTRACT_R001.md). For each legacy row, build the allocation request from `intake_id`, `name`, `existing_product_id`, `classification` and `legacy_aliases`, with `contract: "R001"` and `work_state: "queued"`. Leave the legacy workspace fields unchanged. For the new shirt, take the original request from `03_Registration/APPAREL_ID_ALLOCATION_REQUEST.json`, verify the referenced intake SHA-256, and register the confirmed classification against the existing Apparel workspace category. Use the staged receipt's `request` shape and the production category UUID. Compare existing catalog entries and aliases again before submitting. Export the actual production receipts through the registry API and give Claude the production mapping. Do not use a disposable ID export for naming or moving master files. Apply later intake only after Claude confirms category, type and distinct master. Stop on mismatches and keep prior allocation receipts.

## Migrations and acceptance

The production database is still at `c7e2a1b04d90`. The candidate upgrades in this order:

1. `a54d131ebe20` sales catalog references
2. `b65e242fcf31` exact customer proof approvals
3. `c76f353ada42` manufacturing release and routing
4. `d870464beb53` operation scheduling and assignment
5. `e981575cfc64` model and configuration revisions
6. `f092686dfd75` immutable registry, counters, aliases, manifest history and private CSV/JSON evidence

No migration allocates product IDs. The fresh protected restore verified row fingerprints across 12 existing tables, including 14 retail products, 14 manufacturing products, 14 retail links, one variant, two files, three file versions and one remote-file record. Readiness and permissions passed on the upgraded stack. The earlier pre-allocation downgrade and re-upgrade of the registry migration passed on a separate restore. A second rehearsal against this populated candidate ran the previous production application with the candidate migration tree retained. Authentication, product listing, actual LightBurn download, migration head and preservation of the 15 new identities passed.

- `cd backend && python3 -m pytest -q` against a fresh disposable PostgreSQL URL set through `HOODOO_TEST_DATABASE_URL`. Final result **103 passed in 122.59 seconds**.
- `node backend/tests/forge_phase1.browser.cjs` with Playwright and Chromium installed. Manufacturing navigation and quote customer state checks passed.
- Restored-copy browser acceptance at 1920 × 1080, 1440 × 900, 1024 × 768 and 390 × 844. Eight authenticated captures from the loaded Apparel development and Registration screens. All-product and Apparel counts and role guards passed. This is functional and responsive verification. Design approval remains tracked separately.
- Actual Dropbox `Cuffs-Adult-18.lbrn2`, UPC file version 1, Dropbox revision `661a1fde638259ccd9c41`, 25,974 bytes. SHA-256 `38300010f3536aef576ebf1d839ce2648ccc3438547766a8600e7b9cd9779f17` matched the database and the staged attachment. Staff 200, restricted staff/customer 404, anonymous 401.
- See the [21-item audit defect register](../AUDIT_DEFECT_REGISTER.md), prior [release evidence](../RELEASE_CANDIDATE.md) and [owner decision sheet](../RC_OWNER_DECISIONS.md). No prior production status was promoted.

## Verified backup

A read-only custom-format PostgreSQL dump from the running production database was saved under a private directory on the host. It is excluded from the handoff package. Its SHA-256 was `52971e39648ba6117aeb10cd7c2fa9d2188b05ee420c4a30a8e7a527e306f918`. `sha256sum -c` and a separate `pg_restore --exit-on-error` passed, followed by the checks above. The disposable restore uses a local-only socket and isolated credentials and file storage. No production database or Dropbox writes were required.

Immediately before an **authorized** deployment, use the existing encrypted backup workflow in the [recovery guide](../../../hoodoo-backup-disaster-recovery-guide.md). In the current production worktree, run `ops/run-hoodoo-backup.sh database`, then `website` (includes configuration), `manufacturing` and `verify` on the same recovery point. Coordinate with the scheduled job to avoid splitting the generation. Confirm the logs show all four encrypted archives verified with the same recovery point. Confirm off-host recovery-key custody and restore the database archive into a separate instance before proceeding. The protected rehearsal dump does not replace that fresh complete recovery point.

## Deployment and rollback sequence

1. After authorization, verify the checkout, container image, compose project `hoodoo`, current migration and concurrent Cursor refs. Confirm `DATABASE_URL`, `JWT_SECRET`, `PUBLIC_BASE_URL`, manufacturing storage and owner settings, Dropbox integration and backup credentials by name only. Keep TEST assets disabled and current sales, payments, email, Monitor, Command and Watchdog settings as approved. Record the current code, image ID, migration head and complete backup recovery point.
2. Review the full diff from `1c491b8`. Inspect the approved build and compose configuration in a separate checkout. Plan a maintenance window before touching the mounted production checkout because file changes become visible to the existing API. Stop only the API during the authorized cutover, check out the verified candidate in the intended deployment worktree, then use the existing Compose project and approved configuration to build/recreate only `api` with `--no-deps`. Leave PostgreSQL and its volume intact. App startup applies Alembic. Capture logs and confirm `f092686dfd75` and record preservation before reopening traffic or allocating IDs.
3. Smoke-test authorized login, product views, role controls, recovered file download, storage and Monitor against real read-only records. Confirm the sales/payment/email gates. Production writes and testing with demonstration data are out of scope. Apply production allocations only under the approved migration plan and export actual receipts.
4. If any startup, authorization, data or rollback check fails, pause traffic and revert application and frontend files and the prior image without removing candidate migration files, including the R001 data directory. Restart only the API and verify auth, product listing, exact LightBurn bytes, schema and IDs. Keep all registry allocations, alias records and sequence high-water marks. Do not downgrade a populated registry. If the database genuinely needs recovery, restore the encrypted generation into a new isolated database, verify it, and reconcile post-backup writes and allocations before an authorized cutover.

Keep public sales, payments and outbound email disabled. Keep Forge Command and Watchdog suspended and Monitor operational. No equipment operation, production deployment, production allocation or master-folder migration was performed for this handoff.

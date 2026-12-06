# Hoodoo Forge release candidate

The [consolidated apparel release and Cursor handoff](cursor/APPAREL_RELEASE_HANDOFF.md) supersedes the code baseline, regression totals and migration head in this earlier corrective release report. It preserves the historical defect and design evidence below.

## Shannon actions

1. Decide the Package 004 Receiving reference and the Package 009 Application Status reference together. Use the exact revisions and comparison in [the owner decision sheet](RC_OWNER_DECISIONS.md).
2. Approve or return the remaining visual differences in the authenticated captures. Confirm Claude's final UPC model and its artwork-region manifest before customer use. Review the garment model separately.
3. Give separate production deployment authorization only after the accepted scope and visual exceptions are recorded. Immediately before any authorized deployment, verify a fresh complete production backup and recheck the production and Cursor refs.

## Release baseline

The release code is `387058dcd34989f6a0d8b2c1738fc69c43b5918f` on `codex/forge-audit-fixes`, continued from `1210757`. The reviewed range from production contains 55 changed files and passes `git diff --check`. The running API bind-mounts the clean production checkout at `1c491b8b302e022df86ae5a46a4283a1d3117c69`. The latest recorded Cursor code deployment is `15e64d74d23e796a3a09334ca671962b88c24ed6` with verified recovery point `HAK-20261205T150412`. Its only difference from the production checkout is the deployment-report update. The API container started at 2026-12-06 00:05:14 UTC.

The production worktree and local Cursor corrective branch both point to `1c491b8`. The corrective worktree contains an untracked Claude deployment report, with no tracked differences. The corresponding remote Cursor staff branch points to `794a7f4`, an ancestor 57 commits behind production with zero remote-only commits. The other remote Cursor workstream heads were enumerated. No concurrent tracked Cursor changes were found on the deployment line.

Production Alembic is `c7e2a1b04d90`. The read-only snapshot contains 14 manufacturing products, 2 files, 3 file versions and 3 users. Manufacturing customers, inventory items, quotes, sales orders, work orders and inspections each have zero records. Production sales portal and live payment settings are disabled.

The nginx ingress proxies www and Forge to the same API on port 8004. The API uses PostgreSQL and a private manufacturing store. The runtime has configured `DATABASE_URL`, `JWT_SECRET`, `PUBLIC_BASE_URL`, `MFG_STORAGE_ROOT`, and `MFG_OWNER_EMAIL`. Existing Dropbox integration needs its manufacturing and backup OAuth app settings, redirect base, token key, backup key and work directory. No SMTP or Stripe variable was found among the configured names inspected. Values for credentials and keys were excluded from this report. `MFG_ALLOW_TEST_PROOF_MODELS` defaults to false and must remain false in production. Monitor, Command and Watchdog configuration was untouched.

## Customer-list investigation

Within the retained audit-window logs, Orders-referrer customer-list requests on December 5 returned five HTTP 401s at 23:27–23:32 UTC and four HTTP 200s at 23:56–23:57 UTC. One additional request without that referrer returned 401. On December 6, Orders returned one 404 at 00:11 UTC and six successes at 00:38–00:40 UTC. Audit-window successful responses were 16 bytes, consistent with the verified empty sales customer dataset. No matching nginx proxy errors were found. The matching nginx access records have neither request IDs nor upstream durations. The API log window contained four retained lines, with no customer-list entry or request ID. The database log had 41 retained lines, with no customer-table reference, deadlock or statement timeout.

The customer-list route is a read-only SELECT behind authentication and the sales grant. Missing or invalid authentication returns 401. A signed-in caller without the sales grant receives 404. Each request releases its SQLAlchemy session at completion. The app's database factory does not set a route-specific statement deadline. The proxy read and send timeouts are 3600 seconds. The candidate's customer picker now stops waiting after 12 seconds. Playwright confirmed both the initial loading state and the bounded failure state for a held response.

The original browser event cannot be identified exactly because the audit event has no request ID and the retained logs have no upstream or query timing. The investigation is closed for this candidate. For a future incident, record a generated request ID in both nginx and the API, and retain request duration, upstream status and duration, and the authorization outcome. Never log cookies, tokens or customer data. An uncorrelated historical event is not a release blocker for unrelated corrections.

## Full regression

The final complete backend run passed **101 tests** in 113.14 seconds with a fresh disposable PostgreSQL database and per-run blob storage. The Phase 1 Chromium regression also passed, including the held customer-list deadline. The starting continuation commit separately reproduced four inherited test failures. Three expected removed Orders/Scheduling behavior or the older Alembic head. The fourth expected a history-wide absence of the intentionally seeded old Storage error. The candidate updates those assertions and isolates fixture blob storage across concurrent runs. No failing candidate regressions remained.

## Staging and actual LightBurn file

A read-only production dump was protected in a private directory and restored into a disposable PostgreSQL database. A loopback-only API used local staging file storage, isolated credentials and disabled outbound integration settings. All preserved entity IDs matched before and after the additive upgrade to `e981575cfc64`. There is no new migration beyond the catalog, proof, release, schedule and model-revision migrations in the earlier branch work.

The restored app passed startup, authenticated roles, customer isolation, the customer-to-pickup workflow, exact proof approval and model asset tests. Production Dropbox was accessed only to read the exact remote revision. No production Dropbox write was performed and the staging server did not need Dropbox credentials.

| Actual recovered file | Verified result |
| --- | --- |
| Product association | Ultimate Paw Covers manufacturing product, legacy code `UPC-CFG` |
| Filename and revision | `Cuffs-Adult-18.lbrn2`, file version 1, Dropbox revision `661a1fde638259ccd9c41` |
| Exact bytes | 25,974 bytes, SHA-256 `38300010f3536aef576ebf1d839ce2648ccc3438547766a8600e7b9cd9779f17` matched the production record and the staged download |
| Route authorization | Staff reader 200 with original attachment filename, restricted staff 404, customer 404, anonymous 401 |

The file in this test was the actual remote revision. The release package contains the verification evidence and does not contain the actual file bytes, production dump or test credentials.

## Configurator and exact approval

Staff can restore a saved model, colors and placement from the selected customer and product. A named UV region belongs to an exact model revision. One stored PNG, JPEG or WebP artwork layer can be moved, scaled and rotated within that region. Artwork selection is checked against its saved version when the proof is created. Customers can orbit and zoom only the model and image pinned by their authorized proof. The preview changes neither the proof nor the shared design. Superseded revisions remain visible as history and cannot receive a new decision. TEST models remain unavailable to customer accounts by default. Their staging-only preview shows a TEST label.

## Authenticated visual and responsive evidence

The package includes twelve protected staging captures and direct reference comparison sheets. The measured CSS viewports were 1920 × 1080, 1440 × 900, 1024 × 768 and 390 × 844. The captures use full-page screenshots so below-fold controls are visible. Desktop mockups are included at their native design aspect for comparison.

| Screen | Functional acceptance | Responsive evidence | Visual disposition |
| --- | --- | --- | --- |
| UPC and garment staff configurator | Models, separate regions, stored settings, view presets, placement and pixel changes passed on staging. | Both viewers and their controls loaded at all four sizes. | Package 001 uses side-by-side configuration, viewer and artwork layers, with thumbnail views and inventory/production summaries. This candidate keeps the existing product shell and one artwork layer. Production UPC geometry and owner visual review are pending. |
| Customer proof in Account | Customer-scoped 3D, the exact stored artwork and immutable decisions passed. | Preview and proof controls loaded at all four sizes. | Package 002 is a dedicated approval workspace with a step timeline, measurements, revision cards and prominent approval controls. Package 005 shows the staff customer workspace. The candidate uses an Account section with inline history and an expandable viewer. Owner visual approval remains pending. |
| Purchasing and Receiving | The existing role-aware Purchasing path is preserved. | Phase 1 direct and repeated browser navigation suites pass. | The four Package 004 image pairs are in the package. Three are exact duplicates, and the fourth compares separate workflow designs. The owner decision sheet records how to apply them. |

## Backup and rollback

Immediately before any authorized deployment, use the established production backup service and create a complete encrypted generation covering the database, website, configuration and manufacturing files. Run verification, record the recovery point, validate the checksums and confirm the recovery key is available. Follow [the existing recovery guide](../../hoodoo-backup-disaster-recovery-guide.md). The rehearsal snapshot is not that fresh pre-deployment backup.

For application rollback, preserve the new migration files so the old runtime can recognize the current database head. Revert the application and frontend to the previous deployed source and recreate only the API as authorized. Keep the additive schema and newly written records. This rollback passed on staging using the production runtime at `1c491b8`, the retained migration files, and the upgraded database. Authentication, product listing and the actual LightBurn download passed after restart. If preservation is impossible, stop writes and restore a verified generation into another isolated database first. Reconcile later writes before any cutover. Do not downgrade a populated database.

The [21-item defect register](AUDIT_DEFECT_REGISTER.md) records actual staging results independently of production deployment status.

## Remaining release scope

The functional release candidate does not establish visual approval for any package. The approved configurator reference uses a three-pane design with layer controls, thumbnail views, inventory and production estimates. The candidate exposes revision-bound controls in the existing shell. The customer preview is embedded in Account. The Package 002 and 005 reference layouts and the approved Gantt remain separate visual work. The branch does not add multi-layer artwork editing, automatic artwork alignment across multiple UV islands, or live capacity and shift planning. No TEST geometry is represented as production-ready.

# Hoodoo Forge corrective continuation

Branch `codex/forge-audit-fixes` started from `0d765ad5c23392bcb900c35b8501af01ff5f8b3c`. The work is local and is not cleared for release.

## Implementation and acceptance

The scoped API regression passed 39 tests on a fresh disposable PostgreSQL database. The Phase 1 Playwright navigation and quote state suite passed independently after the staff form changes. The 21-item [defect register](AUDIT_DEFECT_REGISTER.md) records local, staging, and production evidence separately.

A disposable PostgreSQL workflow verified stored customer, quote and catalog selection, artwork and preview uploads, a saved design revision, customer proof approval, order conversion, separate staff release, routed work order, material reservation and issue, operation scheduling and employee assignment, floor operation completion, failed and passing inspections, finished-goods output, and pickup fulfillment. The test seeded an approved product revision and ready checklist snapshot to exercise the existing product-release service. It did not exercise checklist authoring in the same trace. Existing development regression tests exercised the separate checklist and release gate.

The workflow rejected another customer's proof and order, use of another customer's file in a new proof, a superseded design or proof, an unreleased sales line, an unauthorized employee scheduler, overlapping bookings, insufficient stock, an out-of-order operation, unfinished operations at the inspection gate, failed QC, and fulfillment before accepted output. Repeated order conversion, proof decisions by the same actor, work order creation, reservations, finished-goods posting, and pickup use the existing record or ledger entry. All fulfillment in the trace used local pickup.

| Area | Implementation files | Local evidence |
| --- | --- | --- |
| Quote proofs and customer grants | `mfg/proofs.py`, `sales.py`, `sales_models.py`, `routers/mfg_sales.py`, `routers/mfg.py`, `forge/orders.js`, `account.html`, `js/customer-proofs.js` | `test_mfg_proofs.py`, `test_mfg_sales.py`. The portal uses existing explicit customer contacts and the existing disabled-by-default portal setting. It exposes the exact shared proof preview and customer orders. |
| Staff release, routing and floor | `mfg/work_orders.py`, `work_order_models.py`, `routers/mfg_production.py`, `routers/mfg_equipment.py`, `forge/production.js` | Sales lines pin the proof and the separately granted release. Sales work orders pin the approved route revision and copy its sequence. Bookings reserve one work center and one employee per window and enforce ordering and overlap. This is single-resource scheduling, with shift calendars, parallel routing and the approved Gantt still open. |
| Finished goods and fulfillment | `mfg/work_orders.py`, `fulfillment.py`, `sales.py` | The disposable workflow posted accepted output once, rejected early fulfillment and reconciled stock after pickup. A proofed sales line's fulfillment uses the accepted-output ledger item. Existing non-proof orders retain their prior fulfillment path. |
| Model and design revisions | `mfg/configurator.py`, `configurator_models.py`, `routers/mfg_configurator.py`, `forge/products.{html,js}`, `js/mfg-glb-preview.js` | `test_mfg_model_revisions.py` and authenticated Chromium. The GLB is fetched by pinned file version and validated by material name at load. UPC has independent shell, cuff and binding materials. Garment has its own model and mapping. Staff preview supports orbit, zoom, named views and color changes. Designs can pin a model and save colors and normalized placement data in a new revision. Customer preview currently uses the exact proof image or PDF. Live artwork placement on the GLB and customer 3D interaction remain open. |
| Remote file regression | `test_mfg_dropbox.py`, existing protected file route | The fake Dropbox provider served two different byte sequences for the same LightBurn filename. The protected route requested the selected Dropbox revision and rejected restricted accounts before provider access. This fixture does not verify the actual recovered remote file. |

Backend paths in the table are relative to `backend/app/`. A staff proof is created by selecting the quote line and referencing the stored saved-design, artwork and preview versions. Existing Manufacturing Files handles uploads. The staff order workspace uses the existing approved product-release record to release a proofed sales line.

## Database changes and rollback

| Revision | Added records or columns |
| --- | --- |
| `b65e242fcf31` | Proof revision history, exact design and file references, review decision and actor, and an optional proof link on sales-order lines. |
| `c76f353ada42` | Staff release fields, sales-line linkage on work orders, and a pinned route revision. |
| `d870464beb53` | Operation start and end with employee assignment and a database time-window check. |
| `e981575cfc64` | Configurator asset file-version reference and product-family contract, model references on designs, and immutable successor links. |

All upgrades are additive and preserve existing rows. An archive of the earlier disposable database was restored into a separate instance and upgraded from `c7e2a1b04d90` through `e981575cfc64`. That copy contained local Phase 1 fixtures, rather than production data. The older application can be redeployed with additive columns in place after compatibility is tested on staging. Avoid a schema downgrade after writes to the new workflow. Each downgrade drops newly added history or links. If rollback requires data restoration, stop writes, verify the restore point in isolation, and account for any records created after the backup before restoring.

## Authenticated visual evidence

Chromium captured actual loaded pages at 1920 × 1080, 1440 × 900, 1024 × 768 and 390 × 844. The twelve Phase 2 screenshots show the customer proofs and orders section, the UPC TEST geometry with three separately mapped color inputs, and different garment TEST geometry. The test selected a camera preset and changed a material color. Production product geometry and screenshots are outside this evidence.

| Screen | Approved reference to compare | Visual status |
| --- | --- | --- |
| Forge model tab | Package 001 3D Configurator, with UPC-specific model and materials | Local TEST controls verified. Approved layout, production asset, material fidelity and artwork alignment remain open. |
| Customer proofs | Package 002 Customer Approval Portal and Package 005 Customer portal | Functional flow added to the existing Account page. Approved visual comparison and owner acceptance remain open. |
| Scheduling and production | Package 003 Scheduling, Work Order, Shop Floor, Finished Goods | API trace and operational controls added. Approved Gantt, assignment and selected-work-order visual comparisons remain open. |

## Package decisions

- Package 004 contains `Inventory_Item.png` (2026-12-05 06:13:25 UTC), `Material_Rolls.png` (06:13:22), `Stock_Movements.png` (06:13:23), and `Receiving_Suppliers.png` (06:13:26). The separately modified package archive is `Hoodoo_Forge_UI_Package_004.zip` (15:21:22). The archive is cited in the audit for Inventory Item, Roll Lot Color and Stock Movements, as well as Inventory Dashboard and Purchase Orders. The loose Receiving/Suppliers reference depicts a different named workflow from Purchase Orders. These are scope differences in the register, with pixel-level differences and per-file approval history still unverified. Dropbox modification times do not establish approval or supersession. Recommend the named package archive for the three overlapping screens, with separate owner confirmation of Receiving/Suppliers and any loose overrides before implementing them.
- Package 006 Approved R2 remains the baseline for HF-006-02 through HF-006-07. No replacement designs or app-specific integrations were activated.
- Package 009 Application Status needs explicit owner approval of the exact standalone artwork revision and its navigation and data ownership. Existing Monitor, Command and Watchdog behavior was untouched.

## Release readiness

**Hold deployment.** The original unresolved quote customer request was recreated on a held fixture response. The finite deadline and separate error states remain in place. The production request's log correlation, status, timings and exact deployed revision are still unavailable. To close that check, supply read-only ingress and application logs for the audit interval or a correlated retry, plus deployment metadata. To verify the recovered remote file, provide staging with a disposable Dropbox connection and the original `Cuffs-Adult-18.lbrn2` revision and known SHA-256, with a download-enabled staff account and a restricted account.

Before release, verify the exact production commit and Cursor branch divergence, review the complete candidate diff, run the full regression suite, restore a recent production-equivalent backup in isolation, run the migrations and authenticated staging acceptance, verify the recovered remote file, obtain the approved visual decisions and finish the remaining interface acceptance. Create and verify a fresh production backup only when the candidate is ready. The local work did not push, deploy, activate public sales, send email, enable payments, modify automation, or operate equipment.

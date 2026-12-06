# Independent defect register continuation

Local verification uses disposable data. Staging and production verification remain distinct.

## HF-AUD-001 · Legacy Manufacturing

- **Original finding** — In Manufacturing switch to Reports, Purchasing, Sales or Files. Multiple views display Cannot set properties of null (setting innerHTML); Settings can show textContent as well.
- **Cause or gap** — Stale DOM lookups in asynchronous renderers.
- **Implementation** — Retained render-scoped DOM targets and in-shell state handling.
- **Changed files** — mfg/app.js, legacy tab scripts, forge_phase1.browser.cjs.
- **Test evidence and local verification** — Phase 1 Chromium reproduction and regression.
- **Staging** — Pass for the exercised direct-load and delayed-response fixtures. Authenticated restored-app startup and affected workflow checks passed.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Repeat staging navigation.

## HF-AUD-002 · Quote customer picker

- **Original finding** — Customer remained Loading customers after the visible shell settled. Draft creation and line acceptance were not submitted.
- **Cause or gap** — A pending request had no deadline and errors were conflated. The production trigger is unknown..
- **Implementation** — Retained explicit loading, eligible, empty, denied and failed states and idempotent acceptance.
- **Changed files** — forge/orders.js, mfg/sales.py, test_mfg_sales.py.
- **Test evidence and local verification** — Local picker and real fixture draft/accept tests.
- **Staging** — Pass for the bounded held-response case and the authenticated quote-to-order route. The production historical incident could not be correlated.
- **Production** — Read-only ingress, API and database evidence reviewed. Exact historical browser event uncorrelated. Candidate not deployed.
- **Remaining acceptance** — Correlate staging or audit ingress and application logs and verify on the candidate.

## HF-AUD-003 · Quote line identity

- **Original finding** — Screen says a selected variant copies its SKU to description without a stored variant reference. Artwork is a priced line without attachment or proof revision.
- **Cause or gap** — Quote descriptions carried configuration labels without proof and catalog references.
- **Implementation** — Persisted catalog IDs, configuration snapshots, artwork versions and pinned proof IDs.
- **Changed files** — mfg/sales.py, sales_models.py, proofs.py, configurator.py.
- **Test evidence and local verification** — Disposable proof workflow passed.
- **Staging** — Pass for stable catalog identity, exact artwork association and proof pinning on the restored copy.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Staging fixture and production-equivalent asset review.

## HF-AUD-004 · Customer proof

- **Original finding** — Portal tab states customer approval is unavailable. Staff approval lists draft product revisions.
- **Cause or gap** — Customer proof review had no persistent workflow or customer-facing route.
- **Implementation** — Added customer-contact scoped proof history, approval, changes requested and preview endpoints.
- **Changed files** — mfg/proofs.py, routers/mfg_sales.py, account.html, js/customer-proofs.js.
- **Test evidence and local verification** — Positive, cross-customer and superseded-revision checks passed.
- **Staging** — Pass for separate customers, exact proof revision, model and artwork isolation, and customer decisions.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Approved portal visual layout and authenticated staging review.

## HF-AUD-005 · 3D asset and options

- **Original finding** — Ultimate Paw Covers shows no configuration options, no stored model and zero assets.
- **Cause or gap** — UPC had no stored product-specific model or mapping.
- **Implementation** — Separate TEST asset contracts, GLB viewer, named UV regions, live position/scale/rotation, saved revision restoration and proof-scoped customer preview.
- **Changed files** — mfg/configurator.py, configurator_models.py, js/mfg-glb-preview.js, forge/products.js.
- **Test evidence and local verification** — API and authenticated TEST viewer checks passed.
- **Staging** — Pass for separate UPC and garment TEST assets, UV regions, artwork placement and saved configuration restoration. Production geometry remains pending.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Review Claude's final UPC asset, actual UV layout and material fidelity. Approve responsive visual comparisons.

## HF-AUD-006 · Production scheduling

- **Original finding** — No schedule, capacity or dependencies appear. Work-order forms repeat beneath multiple tabs.
- **Cause or gap** — No schedule or employees were stored for operations.
- **Implementation** — Added employee assignment, ordered windows, overlap checks, and Scheduling form.
- **Changed files** — mfg/work_orders.py, work_order_models.py, routers/mfg_production.py, forge/production.js.
- **Test evidence and local verification** — Overlap, ordering and assigned-employee dispatch tested.
- **Staging** — Pass for the single-work-center and employee schedule/overlap checks in the end-to-end trace. Approved Gantt and shift planning remain pending.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Shift calendars, richer capacity and approved Gantt visual comparison.

## HF-AUD-007 · Purchasing

- **Original finding** — Forge sidebar marks Purchasing unavailable. Legacy Manufacturing has a Purchasing section and can expose the JS error.
- **Cause or gap** — Forge hard-coded a disabled entry despite a permitted legacy screen.
- **Implementation** — Preserved grant-aware link and explicit forbidden state.
- **Changed files** — forge/shell.js, mfg/app.js, routers/mfg.py.
- **Test evidence and local verification** — Authorized and restricted staff regressions.
- **Staging** — Purchasing guard passed the complete regression. Approved Purchasing and Receiving visual decisions remain separate.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Candidate staging replay.

## HF-AUD-008 · Release-to-fulfillment

- **Original finding** — Forms and production tabs exist. No live work order was available. Release, employee assignment, stock receipt and fulfillment linkage could not be traced end to end.
- **Cause or gap** — No evidence linked the stages through accepted output and fulfillment.
- **Implementation** — Pinned sales release and route to work orders, gated inspections and fulfillment on accepted records.
- **Changed files** — mfg/work_orders.py, fulfillment.py, sales.py, test_mfg_proofs.py.
- **Test evidence and local verification** — Disposable trace complete with pickup and reconciliation.
- **Staging** — Pass for work order, material issue, assignment, QC, finished output and pickup inventory reconciliation.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Run staging with real catalog, readiness evidence, shifts and documented fulfillment variants.

## HF-AUD-009 · Product visual layout

- **Original finding** — Compared with the approved product list, live table and preview are sparse; references show thumbnails, denser controls and metadata.
- **Cause or gap** — Product view lacks approved hierarchy and layout.
- **Implementation** — Preserved existing product screens apart from functional model controls.
- **Changed files** — forge/products.{js,html}.
- **Test evidence and local verification** — Functional TEST view only.
- **Staging** — Applicable configurator comparison completed. The Product List and Workspace visual implementation remains open.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Approved Package 001 list and workspace comparison.

## HF-AUD-010 · Files and Dropbox

- **Original finding** — File names now link and the Cuffs file downloaded. Approved preview, revision details and Dropbox explorer lacked equivalent verified UI.
- **Cause or gap** — Document preview, explorer and revision details are incomplete.
- **Implementation** — Added exact authorized customer proof preview and verified provider revision selection in a fixture.
- **Changed files** — routers/mfg.py, routers/mfg_sales.py, test_mfg_dropbox.py.
- **Test evidence and local verification** — Exact synthetic revision bytes and filename verified.
- **Staging** — Pass for scoped proof previews and actual recovered LightBurn bytes. Staff document explorer acceptance remains open.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Verify actual remote file, then implement and compare approved staff explorer and previews.

## HF-AUD-011 · Production UI

- **Original finding** — The approved Kanban, selected work-order context and timeline are replaced by tabs and common record forms.
- **Cause or gap** — Production records use common forms in place of approved context panels.
- **Implementation** — Added scheduling and release actions in the existing shell.
- **Changed files** — forge/production.js, forge/orders.js.
- **Test evidence and local verification** — Operational API checks.
- **Staging** — Functional trace passed. Approved Kanban and timeline visuals remain open.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Approved production board, selected-work-order context and timeline.

## HF-AUD-012 · Design Studio R2

- **Original finding** — No dedicated workspace for the six R2 applications was encountered.
- **Cause or gap** — Six R2 Design Studio workspaces were absent.
- **Implementation** — Preserved the Package 006 Approved R2 baseline.
- **Changed files** — None for R2.
- **Test evidence and local verification** — Baseline carried forward.
- **Staging** — No R2 implementation in this candidate. Approved R2 baseline preserved.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Implement HF-006-02 through HF-006-07 against Approved R2 and approved connector contracts.

## HF-AUD-013 · Reports and financial UI

- **Original finding** — No approved Forge report builder, analytics board or invoice workspace was encountered.
- **Cause or gap** — Approved report builder, analytics and financial workspaces absent.
- **Implementation** — Retained repaired legacy reporting.
- **Changed files** — Phase 1 report and sales renderers.
- **Test evidence and local verification** — Legacy direct and delayed navigation passed.
- **Staging** — Full backend regression includes Reports and Sales. Approved workspaces remain open.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Approved Packages 010 and 011 interfaces.

## HF-AUD-014 · Navigation consistency

- **Original finding** — Forge, Manufacturing and Shop Admin use different navigation and styling. Forge rail is mostly text and public/admin shortcuts vary.
- **Cause or gap** — Navigation differs across Forge, Manufacturing and Shop Admin.
- **Implementation** — Retained canonical Purchasing and Accounts links.
- **Changed files** — forge/shell.js, mfg/app.js.
- **Test evidence and local verification** — Role-aware navigation tested.
- **Staging** — Navigation regression passed. Unified shell acceptance remains open.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Full shell comparison and owner acceptance.

## HF-AUD-015 · Account discoverability

- **Original finding** — Shop Admin links to Manufacturing Accounts. Forge main rail has no Accounts destination.
- **Cause or gap** — Forge did not surface the existing Accounts destination.
- **Implementation** — Preserved the admin-filtered link to existing Accounts.
- **Changed files** — forge/shell.js.
- **Test evidence and local verification** — Existing Accounts regressions.
- **Staging** — Accounts access regression passed. Existing route preserved.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Authenticated staging role review.

## HF-AUD-016 · Repeated controls

- **Original finding** — Staff draft quote form appears on the Customer portal tab and other Orders tabs.
- **Cause or gap** — Draft and production forms appeared beneath unrelated tabs.
- **Implementation** — Kept quote form scoped to Orders and added dedicated Scheduling controls.
- **Changed files** — forge/orders.js, forge/production.js.
- **Test evidence and local verification** — Orders tab and portal browser regressions.
- **Staging** — Orders and proof navigation regression passed. Remaining production form placement awaits visual acceptance.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Scope remaining production forms against approved designs.

## HF-AUD-017 · Desktop use of space

- **Original finding** — Monitor renders a narrow central column on desktop. It displays an explicit UTC timestamp and primary agent state.
- **Cause or gap** — Monitor uses a narrow desktop column.
- **Implementation** — Preserved operating Monitor.
- **Changed files** — None.
- **Test evidence and local verification** — No new Monitor visual verification.
- **Staging** — Monitor regression included. No new Monitor visual implementation.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Compare Package 009 Monitor at all four dimensions.

## HF-AUD-018 · Automation operation surfaces

- **Original finding** — No independent approval found for the Package 009 standalone Application Status reference. Command was visually inspected only.
- **Cause or gap** — Standalone Application Status approval is unverified.
- **Implementation** — Preserved existing automation and monitoring behavior.
- **Changed files** — None.
- **Test evidence and local verification** — No automation activation or design change.
- **Staging** — Exact standalone Package 009 PNG and archive revision identified in the owner decision sheet. Approval pending.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Approve exact artwork revision and decide navigation and data responsibilities.

## HF-AUD-019 · Role and customer boundaries

- **Original finding** — Admin session verified. Restricted staff/customer sessions and unauthenticated files were not exercised in this run. No confirmed exposure.
- **Cause or gap** — Customer/role boundaries lacked independent verification.
- **Implementation** — Enforced contact-based proof, file and order isolation and staff permissions.
- **Changed files** — mfg/proofs.py, routers/mfg_sales.py, routers/mfg_production.py.
- **Test evidence and local verification** — Restricted staff and separate customers exercised on disposable data.
- **Staging** — Pass for distinct customer and staff roles against the restored copy, including scoped 3D model, artwork, preview and order routes.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Staging identities and account/session policy acceptance.

## HF-AUD-020 · LightBurn download

- **Original finding** — Earlier audit showed Not authenticated. Current signed-in click downloaded a 25,974-byte file without leaving the product tab.
- **Cause or gap** — Recovered LightBurn browser download required continued protection.
- **Implementation** — Preserved staff route and added exact Dropbox revision test.
- **Changed files** — routers/mfg.py, test_mfg_dropbox.py.
- **Test evidence and local verification** — Fake provider exact revision, filename and denial verified.
- **Staging** — Pass with the actual Dropbox revision, original filename and SHA-256. Allowed staff succeeded. Restricted staff and customer received 404, and unauthenticated requests received 401.
- **Production** — Read-only product association and actual Dropbox revision bytes matched the existing database record. Candidate route acceptance used the staging restore.
- **Remaining acceptance** — Repeat the authenticated download smoke check after any authorized release.

## HF-AUD-021 · Storage foreign-key error

- **Original finding** — Earlier audit displayed the mfg_files.created_by/users error. Current settings showed legacy renderer errors or incomplete data. The prior foreign-key error was not independently reproduced.
- **Cause or gap** — Historical storage file-author error could not be independently reproduced.
- **Implementation** — Retained model registration and fresh remote sync regression.
- **Changed files** — test_mfg_dropbox.py and existing mfg/linking.py.
- **Test evidence and local verification** — Fresh file sync and actor recorded with fake provider.
- **Staging** — Dropbox fixture sync and actor verification passed. Read-only real Dropbox retrieval worked. A fresh synchronization against production Dropbox was outside staging safeguards.
- **Production** — Audit evidence only. No continuation verification or deployment.
- **Remaining acceptance** — Staging provider and historical sync log parity.

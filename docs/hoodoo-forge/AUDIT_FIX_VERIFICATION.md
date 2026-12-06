# Hoodoo Forge audit fixes

Branch `codex/forge-audit-fixes`

Starting commit `1c491b8b302e022df86ae5a46a4283a1d3117c69`

Verification used a disposable PostgreSQL 16 instance, a local authenticated FastAPI app and Chromium, plus browser fixtures for deterministic response delays. The production deployment and data were left untouched. The audit's production Git HEAD remains unverified.

## Root causes and changes

- Legacy renderers resolved shared DOM IDs after asynchronous responses settled. Switching sections removed the elements, and visiting a section again created elements with the same IDs. The affected callbacks now use their original render targets. The baseline browser check reproduced `textContent` errors in Reports and Production and an `innerHTML` error in Purchasing.
- Quote customer loading had no request deadline, and its rejection handler conflated denial and transport failures. The picker now renders distinct outcomes and enables draft creation after selection. The exact production cause of the pending request is still unknown.
- Forge hard-coded a disabled Purchasing entry despite a protected legacy screen. Forge now uses the Manufacturing grant and links to that screen. The legacy path explicitly denies ungranted accounts. Purchasing still uses the existing draft-only recommendation surface.
- The previous synchronization failure mentioned an unregistered SQLAlchemy `users` table. The starting branch already imports it in the linking service. A fixture sync created a new file with its signed-in author's ID, and Storage did not report that error. The download implementation was preserved.
- Accepting through Forge now locks the quote and commits the order, lines and any sales reservation together. Identical retries return the previous order. The legacy convert endpoint retains its duplicate conflict response.
- Catalog IDs are nullable for historical lines. New configured lines validate the selected product and variant. Quote revisions and conversion carry those IDs and retain line descriptions and prices.
- Work-order reservations and output use the original ledger entries to identify retries. Conflicting item or quantity changes are rejected. Accepted output and its ledger entry now commit in one transaction.

## Verification

- 30 backend tests passed in a fresh database across Sales, Dropbox, Forge corrections, Reports, Inventory, Manufacturing files, Products, the manufacturing chain, Production and Fulfillment. After the last work-order and configurator changes, nine focused Production, chain, Configurator and Accounts tests passed.
- Playwright tested direct loads and repeated section switches with held responses. It covered Reports, Purchasing, Sales, Settings, Production, Files, Patterns, Materials and Thread, plus the customer picker and navigation grants.
- The local authenticated browser created a quote for a stored customer, added a line, accepted the quote, and received the same order on replay. It loaded the five audited Manufacturing sections and showed denied Purchasing access for restricted staff.
- API fixtures verified that a staff reader received the exact requested LightBurn revision and the original filename, and a restricted staff account and a customer received 404. A signed-out request received 401. The two revisions used synthetic bytes with the recovered filename.
- Authenticated Orders screenshots were captured after the customer list loaded. Measured CSS viewports were 1920 × 1080, 1440 × 900, 1024 × 768 and 390 × 844. Legacy direct-page screenshots were captured at 1440 × 900. Package visual comparisons and owner acceptance remain open.

## Changed files

- Forge UI: `backend/app/templates/forge/orders.js` and `shell.js`.
- Legacy Manufacturing: `backend/app/templates/mfg/{accounts,app,commerce,floor,fulfillment,inventory,library,patterns,production,reports,sales,setup,shop}.js`.
- API and services: `backend/app/routers/{mfg,mfg_sales}.py` and `backend/app/mfg/{configurator,inventory,sales,sales_models,work_orders}.py`.
- Migration: `backend/alembic/versions/a54d131ebe20_sales_line_catalog_refs.py`.
- Fixture and regression tests: `backend/tests/conftest.py`, `forge_phase1.browser.cjs`, `test_forge_corrective.py`, `test_mfg_dropbox.py`, `test_mfg_phase_chain.py`, `test_mfg_production.py` and `test_mfg_sales.py`.

## Defect register

| Defect | Verified status | Remaining acceptance |
| --- | --- | --- |
| HF-AUD-001 | Fixed and verified in local Chromium for the tested sections. | Run the same authenticated navigation suite against the candidate staging build. |
| HF-AUD-002 | Fixed locally. A real fixture customer was selected, a draft and line were saved, and acceptance and retry returned one order. | Verify customer records and grants with staging identities. The production request that stalled was unavailable for diagnosis. |
| HF-AUD-003 | Partial. Product and variant lineage and historical snapshots passed API tests. | Implement artwork and immutable proof file-revision links. |
| HF-AUD-004 | Open. | Implement customer-bound proof review, approval and change requests, then verify against two customer identities and a distinct staff release. |
| HF-AUD-005 | Open. | Requires a verified Ultimate Paw Covers snowmachine gauntlet model and part/material mapping, plus a separate garment configuration fixture. |
| HF-AUD-006 | Open. | Implement scheduling, capacity, dependencies and employee or shift assignment. |
| HF-AUD-007 | Fixed and verified for allowed and restricted staff. | Repeat the checks on the candidate staging build. |
| HF-AUD-008 | Partial. Reservation and finished-goods retry, conflict behavior and the existing QC gate passed fixture tests. | Link proof and staff release to the work order, then verify routing, assignment, QC, stock posting and fulfillment in one trace. |
| HF-AUD-009 | Open. | Implement and compare the approved Product List and Workspace layouts. |
| HF-AUD-010 | Partial. Storage and protected version download were exercised. | Implement and compare previews, revision details and Dropbox Explorer. |
| HF-AUD-011 | Open. | Implement the production board, selected work-order context and timeline once the workflow records are available. |
| HF-AUD-012 | Open. | Use Package 006 Approved R2 for HF-006-02 through HF-006-07. The six application workspaces and their integration contracts remain open. |
| HF-AUD-013 | Open. | Implement the approved reporting and finance workspaces using existing ledger data and grants. |
| HF-AUD-014 | Partial. Purchasing has one granted destination. | Reconcile the rest of Forge, Manufacturing and Shop Admin navigation. |
| HF-AUD-015 | Forge link added and permission visibility tested. Existing Accounts is reused. | Review the shared shell as part of the interface work. |
| HF-AUD-016 | Partial. The staff quote form now appears only on the main Orders tab. | Scope production forms and complete the separate customer workflow. |
| HF-AUD-017 | Open. | Compare authenticated Monitor builds with the approved reference at all four widths. |
| HF-AUD-018 | Approval pending. | Obtain explicit approval and interface ownership for the standalone Application Status reference. Keep automation inactive during verification. |
| HF-AUD-019 | Partial. Restricted staff and customer download denial, session expiry and existing Accounts tests passed. | Verify organization isolation for customer-facing proofs, files and orders once those routes exist. |
| HF-AUD-020 | Preserved. Signed-in fixture download returned both selected revisions and the original filename. | Verify the recovered production-equivalent file and the exact remote revision in staging. |
| HF-AUD-021 | Could not reproduce with a fresh file and authenticated sync using a fake Dropbox provider. | A staging Dropbox connection with disposable roots and sync history is needed to check provider parity and historical errors. |

The approved baseline is Dropbox `/Hoodoo Forge/System Design/UI-UX/03 Implementation Packages`, Packages 001–011. Package 004 contains both an archive and loose `Inventory_Item.png`, `Material_Rolls.png`, `Stock_Movements.png` and `Receiving_Suppliers.png`. Confirm which matching references govern each screen before accepting Package 004. Package 009 Application Status remains approval-unverified. The local captures are implementation evidence for Phase 1. The registered visual atlas and per-package comparisons remain acceptance work.

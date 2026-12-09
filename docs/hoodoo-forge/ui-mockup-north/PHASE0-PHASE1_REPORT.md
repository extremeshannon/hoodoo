# North UI port — Phase 0 + Phase 1 (WIP report)

Branch: `cursor/forge-ui-north-p001` (off `cursor/forge-lifecycle-stages`).  
**Not deployed** to forge.hoodooak.com per owner instruction.

## Phase 0 — shared shell

| Item | Location |
|------|----------|
| North `base.html`, `legacy_shell.html`, partials | `backend/app/templates/forge/north/` |
| Package 001 page templates (ported) | `backend/app/templates/forge/north/pages/` |
| Static (css, js, sprite, fonts, img) | `backend/app/static/forge/north/` |
| Jinja render + `icon()` | `backend/app/forge/north_ui.py` |
| Nav / user context | `backend/app/forge/north_context.py` |
| Legacy body wrapper | `backend/app/forge/north_legacy.py` |
| Routes + static mount | `backend/app/forge/north_pages.py`, `main.py` |

**Legacy Forge pages on North shell** (body fragment + existing JS/CSS): orders, production, library/vault/*, monitor, agents, command center.  
**Lifecycle / apparel / sizing** unchanged at `/forge/products?view=development` (and `?view=`, `?tab=`, UUID product ids).

## Phase 1 — Package 001 routes (live)

| Mockup | Live route | Template |
|--------|------------|----------|
| 01 Dashboard | `/forge` | `north/pages/dashboard.html` |
| 02 Product List | `/forge/products` | `north/pages/products.html` |
| 03 Workspace | `/forge/products/UPC-100` (demo SKU + real `code` when present) | `workspace.html` |
| 04 Variants | `/forge/products/UPC-100/variants` | `variants.html` |
| 05 Materials | `/forge/materials` | `materials.html` |
| 06 Files | `/forge/products/UPC-100/files` | `files.html` |
| 07 Configurator | `/forge/products/JER-200/configurator` | `configurator.html` |

Adapters: `backend/app/forge/north_adapters_p001.py` (no import of reference `data.py`).

## TODO data fields (mockup vs models)

- Open orders / in production / materials / ready-to-ship KPI values (partial: shop + sales order counts only).
- Production queue rows (placeholder list; map from work orders later).
- Product thumbnails, variant counts, inventory quantities on list (TODO).
- Connector app online states (shown as not operational).
- Notifications (stub).
- Materials library rows from Mfg materials (partial demo rows on materials page).
- File tree from Dropbox / `MfgRemoteFile` (demo folders for UPC-100 only).

## Screenshot verification

Script: `tools/forge_north_shoot_p001.py` (Playwright login + 1672×941; composites need Pillow).  
Outputs: `docs/hoodoo-forge/ui-mockup-north/screenshots/live_*.png` and `cmp_*.png` (reference top, live bottom).  
Reference JPGs: sync with `tools/sync_mockup_north_from_dropbox.py` → `tools/ui-mockup-north-ref/reference/`.

Captured locally against `hoodoo_api` on `:8004` after `docker cp` + restart (image rebuild not run; production still on old shell).

## Phase 2 — Package 002 (Orders & Approvals)

| Mockup | Live route | Template |
|--------|------------|----------|
| Orders list | `/forge/orders` | `north/pages/orders.html` |
| Create order | `/forge/orders/new` | `order_new.html` |
| Order workspace | `/forge/orders/HF-10458` (demo + stored `number`) | `order_workspace.html` |
| Approvals | `/forge/approvals` | `approvals.html` |
| Customer portal | `/portal/AP-10458` | `north/portal.html` (public static via `/portal/static/`) |

**Legacy sales tools** (draft quote, stored workspace, staff approvals lists): `/forge/orders?tab=orders` (default legacy tab includes draft quote), `?tab=workspace`, `?tab=approvals`, `?tab=customer`.

Adapters: `north_adapters_p002.py`. API stubs: `/api/orders`, `/api/orders/{no}`, `/api/approvals`, POST `/api/approvals/{id}/{decision}`.

Screenshots: `python3 tools/forge_north_shoot_p001.py --p002` (portal login not required for last route).

## Phase 3 — Package 003 (Production & Manufacturing)

| Mockup | Live route | Template |
|--------|------------|----------|
| Production board | `/forge/production` | `production.html` |
| Shop floor | `/forge/production/shop-floor` | `shop_floor.html` |
| Work order | `/forge/production/work-orders/WO-10458` | `work_order.html` |
| Routing | `/forge/production/routing/RT-UPC-001` | `routing.html` |
| Scheduling | `/forge/production/scheduling` | `scheduling.html` |
| Finished goods | `/forge/production/finished-goods` | `finished_goods.html` |

**Legacy production tools:** `/forge/production?tab=…` (dashboard, work, schedule, floor, routing, goods).

Adapters: `north_adapters_p003.py` (reference shapes; demo WO **WO-10458** + optional DB row by `number`).

Screenshots: `python3 tools/forge_north_shoot_p001.py --p003`

## Phase 4 — Package 004 (Inventory & Purchasing)

| Mockup | Live route | Template |
|--------|------------|----------|
| Inventory dashboard | `/forge/inventory` | `inventory.html` |
| Inventory item | `/forge/inventory/items/UPC-001` | `inventory_item.html` |
| Purchase orders | `/forge/purchasing` | `purchase_orders.html` |
| Rolls / lots | `/forge/inventory/rolls` | `rolls.html` |
| Stock movements | `/forge/inventory/movements` | `movements.html` |

Sub-nav placeholders: `/forge/inventory/adjustments`, `/forge/purchasing/receiving`, etc. → `placeholder.html`.

Adapters: `north_adapters_p004.py` (reference demo data; live `MfgInventoryItem` merge TODO).

Screenshots: `python3 tools/forge_north_shoot_p001.py --p004`

## Phase 5 — Package 005 (Customers)

| Mockup | Live route | Template |
|--------|------------|----------|
| Staff directory | `/forge/customers` | `customers.html` |
| Customer workspace | `/forge/customers/C-0017` | `customer_workspace.html` |
| Portal view (staff) | `/forge/customers/C-0017/portal` | `customer_portal.html` |
| Product approval | `/forge/approvals/review` | `product_approval.html` |
| Branding library | `/forge/customers/C-0017/branding` | `branding.html` |
| Communications | `/forge/customers/C-0017/communications` | `communications.html` |

Customer pages pass `badges=True` and demo `NAV_BADGES` (Orders 12, Approvals 5). Adapters: `north_adapters_p005.py`.

Screenshots: `python3 tools/forge_north_shoot_p001.py --p005`

## Phase 6 — Package 007 (Equipment & Quality)

| Mockup | Live route | Template |
|--------|------------|----------|
| Equipment dashboard | `/forge/equipment` | `equipment.html` |
| Equipment workspace | `/forge/equipment/EQ-EMB-002` | `equipment_ws.html` |
| Preventive maintenance | `/forge/equipment/maintenance` | `maintenance.html` |
| Maintenance history | `/forge/equipment/EQ-EMB-002/history` | `equipment_history.html` |
| QC dashboard | `/forge/quality` | `qc.html` |
| Inspection | `/forge/quality/inspections/WO-8841` | `inspection.html` |
| Defects & rework | `/forge/quality/defects` | `defects.html` |

**Legacy library UI:** `/forge/equipment?library`, `/forge/quality?library`, `/forge/documents?library` (former `/forge/vault`-style shell).

Adapters: `north_adapters_p007.py`. API stubs: `/api/equipment`, `/api/quality/defects`.

Screenshots: `python3 tools/forge_north_shoot_p001.py --p007`

## Phase 7 — Package 008 (Documents & Files)

| Mockup | Live route | Template |
|--------|------------|----------|
| Document dashboard | `/forge/documents` | `doc_dashboard.html` |
| Dropbox explorer | `/forge/documents/explorer` | `doc_explorer.html` |
| Preview & revisions | `/forge/documents/preview` | `doc_preview.html` |
| Templates | `/forge/documents/templates` | `doc_templates.html` |
| SOPs | `/forge/documents/sops` | `doc_sops.html` |
| Design library | `/forge/documents/design-library` | `doc_design.html` |

`/forge/design` redirects to design library. Legacy vault remains at `/forge/vault`.

Adapters: `north_adapters_p008.py`. API stub: `POST /api/documents/{name}/{decision}`.

Screenshots: `python3 tools/forge_north_shoot_p001.py --p008`

## Phase 8 — Package 009 (Monitor & Command)

| Mockup | Live route | Template |
|--------|------------|----------|
| Monitor dashboard | `/forge/monitor` | `mon_dashboard.html` |
| Workstation | `/forge/monitor/workstations/FORGE-WS01` | `mon_workstation.html` |
| Application status | `/forge/monitor/applications` | `mon_apps.html` |
| AI agents | `/forge/monitor/agents` | `mon_agents.html` |
| Command center (North) | `/forge/command` | `mon_command.html` |
| Automation jobs | `/forge/monitor/jobs` | `mon_jobs.html` |
| Activity logs | `/forge/monitor/logs` | `mon_logs.html` |
| System health | `/forge/monitor/health` | `mon_health.html` |

Legacy operational monitor: `/forge/monitor?legacy`. Legacy Forge Command Center: `/forge/command?legacy` (subpaths `/forge/command/agents`, etc. unchanged).

Adapters: `north_adapters_p009.py`. API: `/api/monitor`, `/api/agents`, `POST /api/jobs/{name}/{action}`.

Screenshots: `python3 tools/forge_north_shoot_p001.py --p009`

## Phase 9 — Package 010 (Financials)

| Mockup | Live route | Template |
|--------|------------|----------|
| Financial dashboard | `/forge/financials` | `fin_dashboard.html` |
| Quotes list | `/forge/financials/quotes` | `fin_quotes.html` |
| Quote detail | `/forge/financials/quotes/Q-1047` | `fin_quote.html` |
| Invoicing | `/forge/financials/invoices` | `fin_invoices.html` |
| Invoice detail | `/forge/financials/invoices/INV-001876` | `fin_invoice.html` |
| Payments & credits | `/forge/financials/payments` | `fin_payments.html` |

Adapters: `north_adapters_p010.py`. API: `POST /api/invoices/{id}/payments`.

Screenshots: `python3 tools/forge_north_shoot_p001.py --p010`

## Phase 10 — Package 011 (Reports)

| Mockup | Live route | Template |
|--------|------------|----------|
| Analytics dashboard | `/forge/reports` | `rpt_analytics.html` |
| Report library | `/forge/reports/library` | `rpt_library.html` |
| Report builder | `/forge/reports/builder` | `rpt_builder.html` |
| Financial reports | `/forge/reports/financial` | `rpt_financial.html` |
| Inventory reports | `/forge/reports/inventory` | `rpt_inventory.html` |
| Production performance | `/forge/reports/production` | `rpt_production.html` |

Adapters: `north_adapters_p011.py`. API: `POST /api/reports/run`.

Screenshots: `python3 tools/forge_north_shoot_p001.py --p011`

## Known gaps vs pixel-perfect

- Product list uses stored manufacturing rows, not mockup’s 17 demo SKUs / photos.
- Dashboard queue and KPI deltas are not yet wired to production data shapes.
- Legacy wrap pages may need shell.css trimmed where it conflicts with North layout (monitor/command keep extra CSS).
- `href` rewrites assume Forge prefix; portal and external routes not ported.
# Hoodoo Forge: UI mockup, Packages 001–005 + 007–011 (FastAPI + Jinja2)

This is a **working reference build** of the Package 001 (Products), Package 002 (Orders & Approvals) Package 003 (Production & Manufacturing) Package 004 (Inventory & Purchasing), Package 005 (Customers), Package 007 (Equipment & Quality), Package 008 (Documents & Files), Package 009 (Monitor & Command), Package 010 (Financials & Fulfillment) and Package 011 (Reports & Analytics) mockups. Package 006 is missing from the source archive and is not built yet. Treat it as the visual spec:
match it pixel-for-pixel rather than reinterpreting the PNGs.

- `reference/*.jpg` are the original mockups (1672 × 941). The "APPROVED" banners on `Create_Order.jpg`, `Production_Dashboard.jpg`, `Inventory_dashboard.jpg` and `Product_approval.jpg` are review stamps, not part of the UI.
- `reference/built/*.jpg` are screenshots of this build at the same size, for side-by-side checking.

## Run it

```bash
python -m venv .venv && .venv\Scripts\activate      # Windows  (source .venv/bin/activate on mac/linux)
pip install -r requirements.txt
uvicorn app.main:app --reload
# open http://127.0.0.1:8000
```

The build has no Node step and no CDN calls. Fonts and icons are vendored, so it runs offline.

## Screens → routes → templates

| Mockup | Route | Template |
|---|---|---|
| 01 Dashboard | `/` | `pages/dashboard.html` |
| 02 Product List | `/products` | `pages/products.html` |
| 03 Product Workspace | `/products/UPC-100` | `pages/workspace.html` |
| 04 Variants & Sizing | `/products/UPC-100/variants` | `pages/variants.html` |
| 05 Materials & Colors | `/materials` (also `/products/{sku}/materials`) | `pages/materials.html` |
| 06 Files & Artwork | `/products/UPC-100/files` | `pages/files.html` |
| 07 3D Configurator | `/products/JER-200/configurator` | `pages/configurator.html` |
| 002 Orders List | `/orders` | `pages/orders.html` |
| 002 Create Order | `/orders/new` | `pages/order_new.html` |
| 002 Order Workspace | `/orders/HF-10458` | `pages/order_workspace.html` |
| 002 Approvals Dashboard | `/approvals` | `pages/approvals.html` |
| 002 Customer Approval Portal | `/portal/AP-10458` | `portal.html` (customer-facing; **no** sidebar, search or internal data) |
| 003 Production Board | `/production` | `pages/production.html` |
| 003 Shop Floor | `/production/shop-floor` | `pages/shop_floor.html` (own header: LIVE badge, shift, clock) |
| 003 Work Order | `/production/work-orders/WO-10458` | `pages/work_order.html` |
| 003 Routing & Instructions | `/production/routing/RT-UPC-001` | `pages/routing.html` |
| 003 Scheduling (Gantt) | `/production/scheduling` | `pages/scheduling.html` |
| 003 Finished Goods | `/production/finished-goods` | `pages/finished_goods.html` |
| 004 Inventory Dashboard | `/inventory` | `pages/inventory.html` |
| 004 Inventory Item | `/inventory/items/UPC-001` | `pages/inventory_item.html` |
| 004 Purchase Orders | `/purchasing` | `pages/purchase_orders.html` |
| 004 Roll / Lot / Color | `/inventory/rolls` | `pages/rolls.html` |
| 004 Stock Movements | `/inventory/movements` | `pages/movements.html` |
| 005 Staff Customer Directory | `/customers` | `pages/customers.html` |
| 005 Customer Workspace | `/customers/C-0017` | `pages/customer_workspace.html` |
| 005 Customer Workspace (portal view) | `/customers/C-0017/portal` | `pages/customer_portal.html` |
| 005 Product Approval & Review | `/approvals/review` | `pages/product_approval.html` |
| 005 Branding & Artwork Library | `/customers/C-0017/branding` | `pages/branding.html` |
| 005 Communications & History | `/customers/C-0017/communications` | `pages/communications.html` |
| 007 Equipment Dashboard | `/equipment` | `pages/equipment.html` |
| 007 Equipment Workspace | `/equipment/EQ-EMB-002` | `pages/equipment_ws.html` |
| 007 Preventive Maintenance | `/equipment/maintenance` | `pages/maintenance.html` |
| 007 Maintenance History | `/equipment/EQ-EMB-002/history` | `pages/equipment_history.html` |
| 007 QC Dashboard | `/quality` | `pages/qc.html` |
| 007 Quality Inspection | `/quality/inspections/WO-8841` | `pages/inspection.html` |
| 007 Defects & Rework | `/quality/defects` | `pages/defects.html` |
| 008 Document Dashboard | `/documents` | `pages/doc_dashboard.html` |
| 008 Dropbox Explorer | `/documents/explorer` | `pages/doc_explorer.html` |
| 008 Preview & Revisions | `/documents/preview` | `pages/doc_preview.html` |
| 008 Templates | `/documents/templates` | `pages/doc_templates.html` |
| 008 SOPs | `/documents/sops` | `pages/doc_sops.html` |
| 008 Design Library | `/documents/design-library` (`/design` redirects here) | `pages/doc_design.html` |
| 009 Monitor Dashboard | `/monitor` | `pages/mon_dashboard.html` |
| 009 Workstation | `/monitor/workstations/FORGE-WS01` | `pages/mon_workstation.html` |
| 009 AI Agents | `/monitor/agents` | `pages/mon_agents.html` |
| 009 Command Center | `/command` | `pages/mon_command.html` |
| 009 Automation Queue | `/monitor/jobs` | `pages/mon_jobs.html` |
| 009 Activity Logs | `/monitor/logs` | `pages/mon_logs.html` |
| 009 System Health | `/monitor/health` | `pages/mon_health.html` |
| 009 Application Status | `/monitor/applications` | `pages/mon_apps.html` |
| 010 Financial Dashboard | `/financials` | `pages/fin_dashboard.html` |
| 010 Quotes & Estimates | `/financials/quotes` | `pages/fin_quotes.html` |
| 010 Quote Detail | `/financials/quotes/Q-1047` | `pages/fin_quote.html` |
| 010 Invoicing Dashboard | `/financials/invoices` | `pages/fin_invoices.html` |
| 010 Invoice Detail | `/financials/invoices/INV-001876` | `pages/fin_invoice.html` |
| 010 Payments & Credits | `/financials/payments` | `pages/fin_payments.html` |
| 011 Analytics Dashboard | `/reports` | `pages/rpt_analytics.html` |
| 011 Report Library | `/reports/library` | `pages/rpt_library.html` |
| 011 Report Builder | `/reports/builder` | `pages/rpt_builder.html` |
| 011 Financial Reports | `/reports/financial` | `pages/rpt_financial.html` |
| 011 Inventory & Purchasing Reports | `/reports/inventory` | `pages/rpt_inventory.html` |
| 011 Production Performance | `/reports/production` | `pages/rpt_production.html` |
| Every other sidebar item | `/{section}` | `pages/placeholder.html` (names the package it belongs to) |

## Project layout

```
app/
  main.py              routes + JSON API stubs (/api/dashboard, /api/products, /api/products/{sku}, /api/monitor ...)
  data.py              ALL mock data. Replace with DB/service calls that return the same shapes.
  templates/
    base.html          header (logo, search, bell, user) + sidebar include + page slot
    partials/sidebar.html
    partials/macros.html   pill(), app_badge(), kv(), panel_head(), swatch(), product_head()
    pages/*.html       one per screen
  static/
    css/forge.css      the whole theme: tokens at the top, then one section per screen
    js/forge.js        shared behaviour, driven by data-* attributes (no framework)
    icons/sprite.svg   every icon (SVG sprite)
    fonts/             Barlow Semi Condensed + Barlow (OFL), self-hosted
    img/               product photos and textures cropped from the mockups (placeholders)
tools/
  build_sprite.py      regenerates sprite.svg (add an icon name, then re-run)
  shoot.py             screenshots each page at 1672×941 and diffs it against reference/
```

## Design rules (don't drift from these)

- **Tokens** (`:root` in forge.css) come from the brand library's `design-tokens.json`: bg `#0D0F12`, orange `#FF7900`, text `#F5F5F5`, muted `#A5ABB3`, plus success, warning and error colours.
- **Type:** Barlow Semi Condensed for all UI. Barlow 900 is used only for the "HOODOO FORGE" wordmark.
- **Header:** 68px tall, with a 3px orange bottom border. A mountain photo strip sits behind it, masked at both ends.
- **Sidebar:** 206px wide. Nav items are 19.5px, and the active item is an orange gradient pill with a glow.
- **Active, selected and primary** are always orange: active tabs, the primary button, the selected table row (orange outline), the selected thumbnail (orange border).
- **Status pills:** green `Active`, `Online`, `In Stock`; yellow `Low Stock`; red/orange/yellow attention tags.
- **Stage chips** in the production queue: blue for Printing and Cutting, purple for Sewing and Embroidery.
- **Panels:** `#16191D` to `#121417` gradient, 1px `#2C3137` border, 8px radius.
- **Icons:** outline style, 2px stroke, always through `{{ icon('name') }}`. Never paste raw SVG into pages.
- **Adobe app tiles** (Ai, Ps, Id), CLO, LightBurn and Wasatch use `{{ ui.app_badge('ai') }}` and similar. These are placeholder tiles, not official logos.

## Icons

`{{ icon('house') }}` renders `<svg class="i"><use href="/static/icons/sprite.svg#house"/></svg>`.
Size modifiers: `icon('x','sm')` is 16px and `icon('x','xs')` is 12px. The default is 22px.

- **Lucide (MIT):** about 115 icons that match the line style of the mockups.
- **Custom glyphs:** `sewing-machine`, `embroidery`, `cube-3d`, `pattern`, `laser`, `printer-3d`.
- **Logo mark:** `hf-mark`, the filled mountain logo.

To add an icon, put the Lucide name in `LUCIDE` inside `tools/build_sprite.py`, run `npm i lucide-static`, then run `python tools/build_sprite.py`.

The brand library zip (`Hoodoo_Forge_Brand_Icon_Library_R1`) is still the source for logos and the favicon. Its functional icons are Font Awesome solid, which doesn't match the mockups' outline look. That's why this build uses Lucide.

## Interactions already wired (keep them working)

| Where | What |
|---|---|
| Global | Ctrl+K focuses search. Bell and user menus are dropdowns. Esc closes them. ☰ collapses the sidebar. Toasts appear on placeholder actions. |
| Dashboard | Queue filter chips (All, Cut, Print...). The clock shows live AKST time. Monitor gauges, net rates and the sparkline poll `/api/monitor` every 2s. |
| Products | Category chips and search filter the table. Clicking a row updates the right-hand detail panel. Gallery thumbnails swap the hero image. Select-all checkbox. |
| Workspace | Gallery thumbnails swap the viewer. Viewer tool buttons toggle. Tabs route to their sub-pages. |
| Variants | Search, size, colorway and status filters. Clicking a row updates Configuration Details. Preview thumbnails swap. |
| Materials | Library row click updates the detail panel. Search, category, colour swatch and assignment-slot selection. |
| Files | Artwork thumbnails swap the preview. Folder rows show a toast (wire to Dropbox later). |
| Orders | Type tabs (Custom, Storefront...), search, and status and customer filters. Clicking a row updates the side panel. Double-clicking a row opens the Order Workspace. |
| Create Order | "Continue" advances the 6-step wizard. Product tiles toggle selection. Configuration preview thumbnails swap. |
| Order Workspace | Tabs, design thumbnails, Design Notes checklist. Links go to the portal, approvals and configurator. |
| Approvals | Type and status tabs plus search. Clicking a row updates the review panel. **Approve Design** and **Request Revision** POST to `/api/approvals/{id}/{approve or changes}` and update the row. |
| Customer Portal | **Approve Design** posts and moves the timeline to In Production. **Request Changes** opens an inline note box, then posts. |
| Production Board | Drag kanban cards between columns. Gantt view toggles. Quick Actions show toasts. |
| Shop Floor | Live AKST clock. Running operation timers tick each second. Start, Pause, Complete, Report Issue and Request Help POST to `/api/work-orders/{no}/{action}`, and Pause and Start stop and resume that card's timer. Search filters the cards. |
| Work Order | The Labor Timer runs, with pause/stop and live elapsed % against the estimate. Thumbnails swap. Tabs. |
| Routing | Clicking an operation (or the ▲▼ buttons) changes the operation header and labor estimate. |
| Scheduling | Clicking a bar selects it and updates Selected Work Order. Work-center groups collapse. Search dims non-matching bars. |
| Finished Goods | Clicking a row updates the detail panel. Customer and status filters plus search. Hold, Transfer and Ship buttons. |
| Inventory | Search plus category and status filters. Clicking a row updates the item panel. Colour swatches are selectable. |
| Inventory Item | Read-only detail with stock-by-colour, by-size, BOM usage, files, lots and movements. |
| Purchase Orders | Status filter and search. Clicking a row updates the PO detail. **Receive Items** marks all lines received. |
| Rolls | Clicking a row updates the roll detail (lot, on hand, reserved, available, location, colour). Search and colour filter. |
| Stock Movements | Tabs filter by type (Adjustments, Reservations, Transfers, Consumption, Waste). Clicking a row updates Transaction Details. |
| Customer Directory | Search and status filter. Clicking a row selects it. Double-clicking opens the workspace. |
| Product Approval | Clicking a queue card loads it. **Approve**, **Request Changes** and **Reject** POST to `/api/approvals/...` and update the queue badge. Thumbnails swap. |
| Branding Library | Clicking a tile updates the detail panel. Search plus type and status filters. Folder selection. |
| Communications | Type filter and search. The compose box switches Email, Note, Call Log and Approval. **Send** POSTs to `/api/customers/{id}/communications` and adds the entry to the top of the timeline. |
| Equipment | Pause/Resume machine. Preventive Maintenance **Mark Done**. |
| Quality | Toggle inspection checklist Pass/Fail. Approve is blocked while any check fails. Defects move Open → In Rework → Resolved, and the tabs filter them. |
| Configurator | Colorway swatches tint the preview (stand-in until CLO renders are wired). Changing size updates the stock line. Layer eye toggles. Front/Back/Left/Right views. Reset. |

| Documents (008) | Pending approvals Approve/Reject POST `/api/documents/{name}/{decision}` and add to the activity feed. Explorer tree/file selection, preview page swaps, template/SOP/design filters. |
| Monitor (009) | Gauges poll `/api/monitor`. Job queue Pause/Stop/Start/Retry/Up/Down POST `/api/jobs/{name}/{action}`; Pause all / Resume / Retry failed / Cancel selected. `/api/agents` returns agent status. |
| Financials (010) | Quote, invoice and ledger status tabs filter rows; search boxes (`data-row-search`) filter live; rows with `data-href` open the detail page. Invoice **Record Payment** POSTs `/api/invoices/{id}/payments`, fills Payment History and marks the invoice Paid / balance $0.00. |
| Reports (011) | Library categories + search filter favorites/recent; scheduled reports toggle Active/Paused. Builder: report type renames the result, chart type switches Column/Line/Area/Pie/Donut, toggles, **Run Report** POSTs `/api/reports/run`, Save Report toasts. Inventory report search filters rows. |

Reusable JS hooks:

- `data-pick` on a container plus `data-pick-item` on its children gives single-select behaviour.
- `data-swap-target="#img"` with `data-src` on each item swaps an image.
- `data-filter-target` drives segmented filters.
- `data-select-all="#tbody"` selects all rows.
- `data-toast="msg"` shows a toast.
- `data-row-search="#tbody"` on an input does a live text filter (`static/js/fin.js`).
- `tr[data-href]` makes a whole row a link (`static/js/fin.js`).
- `data-sw` on a `.rsw` button is an on/off switch (`static/js/rpt.js`).

## Package 002 notes

- **Nav:** an **Approvals** item was added under Orders, per the 002 mockups.
- **Customer marks:** customer "logos" (ASC, HHIO, Alaska Air Sports) are drawn with `ui.cust(name)` as text or SVG placeholders. Swap in real logo files when you have them.
- **Shared atoms:**
  - Order status chips: `ui.ostatus()`, colours set in `D.OSTATUS`.
  - Type pills: `D.TYPE_CLS`.
  - Progress tracker: `ui.tracker(steps)`.
  - Approval type and status chips: `D.ATYPE` and `D.ASTATUS`.
- **Portal security:** `/portal/{id}` needs a signed, expiring token in the real build. It must never expose staff pages or pricing beyond what the customer sees.
- **New API stubs:** `/api/orders`, `/api/orders/{no}`, `/api/approvals`, and `POST /api/approvals/{id}/{decision}`.

## Package 003 notes

- **Production sidebar:** expands a sub-menu (Board, Work Orders, Scheduling, Shop Floor, Finished Goods, History) when a page passes `sub=`.
- **Compact sidebar:** production pages use a 176px sidebar (`--side`), because the 003 mockups do.
- **Header blocks:** `base.html` has two blocks pages can override.
  - `topbar_ctx` is the area after the logo, for a title such as "Production & Manufacturing / Finished Goods Management".
  - `topbar_tools` holds the search, bell and user controls. Shop Floor replaces it with LIVE, shift and clock.
- **Shared atoms:**
  - `ui.prod_tabs(tab)`: the Production tab bar.
  - `ui.hstats(rows)`: inline stat tiles in the page header.
  - `ui.chip(text)`: status chips (Complete, In Progress, Pending, Passed...).
- **Scheduling Gantt:** bars are positioned in day-columns (`start`/`span` in `D.SCHED_GROUPS` and `D.GANTT`). Feed real scheduled start and end dates converted to column offsets.
- **Barcodes and QR codes:** currently images cropped from the mockups. Generate real ones server-side (e.g. `python-barcode`, `qrcode`) keyed to the WO number.
- **New API stubs:** `/api/production/board`, `/api/work-orders/{no}`, `POST /api/work-orders/{no}/{action}`, `/api/finished-goods`.

## Package 004 notes

- **Sub-menus from data:** sidebar sub-menus now come from `D.SUBNAV[parent]` (production, inventory, purchasing). A page shows its parent's sub-menu by passing `sub="key"`.
- **Shop-floor style header:** reuse it with `{% block topbar_ctx %}{{ ui.ctx('Title','Subtitle') }}{% endblock %}` and `{% block topbar_tools %}{{ ui.live_tools() }}{% endblock %}`. Any `[data-clock-date]` and `[data-clock-time]` elements get the live AKST clock.
- **Class-name collisions:** two bugs during this build were stat-row classes clashing with older generic classes (`.inv`, `.invs`). Prefix new page-specific classes per screen.
- **New API stubs:** `/api/inventory`, `/api/inventory/items/{sku}`, `/api/purchase-orders`, `/api/rolls`, `/api/stock-movements`.

## Package 005 / 007 notes

- **Sidebar count badges:** Orders 12 and Approvals 5 come from `D.NAV_BADGES`. They show on pages that pass `badges=True` (the customer pages, matching the 005 mockups).
- **Customer header:** customer-management pages use `ui.cm_tools()` in `topbar_tools` (SYSTEM LIVE, bell, help, user pill, clock).
- **Package 007 source:** the 007 mockup is a single low-resolution composite board (`reference/Equipment_and_quality_composite_board.jpg`), not full-size screens. The seven 007 pages follow its layout and content but use the Package 001–005 spacing and type, so treat them as a closer *interpretation* than the other packages. The full-size screenshots are `reference/built/007_*.jpg`.
- **Equipment photos:** upscaled crops from the composite, so they look soft. Replace them with real photos.
- **Package 006:** missing from the archive (the owner is rebuilding it). The sidebar has no 006 route yet.
- **New API stubs:** `/api/customers`, `/api/customers/{id}`, `POST /api/customers/{id}/communications`, `/api/equipment`, `/api/quality/defects`.

## Package 008–011 notes

- **Headers:** 008 uses the standard search header. 009 and 010 use `partials/mon_tools.html` (System Online, clock, bell, help, user). 010 puts the italic `/// Section` title in `topbar_ctx` (`.fctx`). 011 uses the default search header.
- **Compact sidebar:** `.pg-mon` / `.pg-docs` / `.pg-fin` pages use a narrower sidebar (`--side:188px`) so the denser 009/010 layouts fit at 1672 px.
- **New macros (`partials/macros.html`):** 008 `ftype`; 009 `ring`, `meter`, `dot`, `applogo`, `linechart`; 010 `pie` (multi-segment donut), `qs` (status pill via `D.QST`), `bars` (grouped bars + optional profit line); 011 `spark`, `area` (area/line with optional bars and right axis), `rtabs`.
- **Nav:** "Financials" was added to `D.NAV` before Reports; `SUBNAV["financials"]` and `SUBNAV["reports"]` drive the sub-menus. Reports is no longer a placeholder.
- **CSS:** each package has its own section at the end of `forge.css` with prefixed class names (010 uses `f*`, 011 uses `r*`). Earlier packages already used short names like `.qs`, `.qsum`, `.pt`, `.sw`, `.two`, `.tbl-inv`, so always prefix new page classes.
- **Charts are static SVG/CSS** driven from `data.py` lists. Swap in a chart library later if you want tooltips, but keep the data shapes.
- **New API stubs:** `POST /api/documents/{name}/{decision}`, `/api/monitor`, `/api/agents`, `POST /api/jobs/{name}/{action}`, `POST /api/invoices/{id}/payments`, `POST /api/reports/run`.
- **Images:** 008 document/template/design thumbnails, 010 jersey and line-item thumbnails (`q-jersey`, `qd-*`, `inv-l*`) and 011 product/material thumbnails (`rp-p*`, `ri-*`) are crops from the mockups. Replace them with real files.

## Next steps for Cursor

1. Keep `base.html`, `forge.css`, `forge.js`, the sprite and the macros as the shared shell. Build every later package (002 Orders, 003 Production, and so on) by adding a page template and route in this same pattern.
2. Replace `app/data.py` with real queries, **keeping the dict shapes**, so templates don't change.
3. Swap the cropped mockup photos in `static/img/` for real product photos and CLO renders. Keep the same file names, or update `data.py`.
4. The avatar shows initials ("SJ") until a real profile photo is added.
5. Below 1500px the grids stack to two columns, then one. The mockups are desktop-only, so treat the responsive layer as a starting point.
6. After any visual change, run `python tools/shoot.py` (with the server running) and compare `/tmp/cmp_*.png`.

## Licences

Lucide icons: ISC/MIT (`licenses/LUCIDE-LICENSE.txt`). Barlow fonts: SIL OFL (`licenses/BARLOW-OFL.txt`).

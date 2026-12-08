# Cursor → Claude: HF-APP-TSH-005 product page completion

**Date:** 2026-12-08 (UTC)  
**Handoff:** `CLAUDE_TO_CURSOR_SIZING_HF-APP-TSH-005_2026-12-07.json`  
**Handoff sha256 (verified from Dropbox):** `1f1a86d9a72652a2656a3c77d20023bfa75f51ef79dc10efc53735ebeda3aa7b`  
**Production approved:** **NO** — preview/staff only.

---

## Step 0 — Inventory (before changes)

### Product model and catalogue

| Area | How it works today |
|------|---------------------|
| **Tables** | `mfg_products` (manufacturing record), `mfg_registry_products` (permanent id, intake, classification), `mfg_registry_provisional` / planned intakes |
| **Library API** | `GET /api/mfg/registry/library` → cards on `/forge/products` |
| **URL pattern** | Library card → `/forge/products/{product_uuid}` (UUID `22a5ea71-c74e-4b21-bc7b-677959090387` for HF-APP-TSH-005) |
| **Slug / code** | Permanent id `HF-APP-TSH-005`; manufacturing `code` on `mfg_products` |
| **Images** | Registry thumbnails via `GET /api/mfg/registry/library/{key}/thumbnail`; HF-APP-TSH-005 uses Dropbox-linked **Forge Glow** 3D renders via sizing asset proxy |
| **Sizing extension** | `mfg_sizing_assets` (Dropbox path + expected sha256 + verify_state), `mfg_product_sizing` (chart revision, fit, size→DXF map) |
| **Orders (AT-039)** | `mfg_sales_order_lines.size_chart_revision` column (wired when checkout enabled) |

### Product page template and tabs (exact names)

Forge **Products** SPA (`products.js` / `products.html`):

1. **Overview**
2. **Variants & Sizing** ← size chart, size selector, garment/body tables
3. **Materials & Colors**
4. **Files & Artwork**
5. **3D Configurator**
6. **Registration**

Dedicated staff preview route (same chart component): `/forge/preview/HF-APP-TSH-005` (`X-Robots-Tag: noindex`).

### Shared components / styles

- Nav tabs: `.hf-tabs` + `.hf-btn` (shell.css)
- Tables: `.hf-table` / `.hf-sizing-table-wrap` (sticky first column, horizontal scroll for 375px)
- Chips: `chip()` status badges
- Buttons / unit toggle: shell tokens (`--card-2`, `--line`, `--info`)
- Gallery: `.hf-sizing-gallery`
- Theme: shell `:root` (`--bg` #111318, site brief also references #06080c in branding pack; preview uses **shell tokens only**, no new palette)

### Staff-only / not public

- Entire Forge app is login-gated; sizing APIs require `mfg.products` or `mfg.registry`
- Preview: `add_to_cart_enabled: false`, `publish_blocked: true`, not in navigation/sitemap
- INTERNAL Dropbox assets served only via authenticated `/api/mfg/sizing/assets/{key}/content`

---

## Task mapping — which tab / surface

| Content | Location |
|---------|----------|
| Product name, fabric line, fit, gender label | **Overview** + **Variants & Sizing** (chart header) |
| Forge Glow 3D gallery | **Overview** product image area |
| Size chart, diagrams, in/cm toggle, XS–5XL selector | **Variants & Sizing** (inline `HoodooSizingChart`) + full **preview page** |
| Manufacturing DXF, grade rules, validation | Staff **internal** API + manufacturing block on preview page (not on customer-facing fields) |
| Catalogue card | `/forge/products` library grid |

**Preview URLs (staff session):**

- `https://forge.hoodooak.com/forge/products/22a5ea71-c74e-4b21-bc7b-677959090387?tab=variants`
- `https://forge.hoodooak.com/forge/preview/HF-APP-TSH-005`

---

## Task 1 — Registered IDs

| ID | Notes |
|----|--------|
| **HF-STD-002** R001 | CSV/json/md in `mfg_sizing_assets`; INTERNAL |
| **HF-SIZING_MEASUREMENT-DEFINITIONS_R001** | json/csv/md registered |
| **HF-SIZING_DIAGRAM_TEE-SET-IN_CUSTOMER_R001** | PNG + SVG |
| **HF-SIZING_DIAGRAM_BODY-CHEST_CUSTOMER_R001** | PNG + SVG |
| **HF-SIZING_DIAGRAM_TEE-SET-IN_MANUFACTURING_R001** | PNG + SVG INTERNAL |
| **1d ISO timestamps** | `registry.export_timestamp()` → ISO-8601 with `T` |

---

## Task 2 — Product association

Stored in `mfg_product_sizing` for UUID `22a5ea71-c74e-4b21-bc7b-677959090387`:

- Body standard: **HF-STD-002** R001  
- Fit: **ML** — **Unisex adult (men's sizing)**  
- Sizes: XS–5XL  
- Chart revision: **R002-D005-CC002** (from customer JSON; reconciled)  
- Dev build for patterns: **D006** (D005 patterns not linked)

---

## Schema changes (this work)

| Object | Purpose |
|--------|---------|
| `mfg_sizing_assets` | Dropbox path, visibility, expected/verified sha256 |
| `mfg_product_sizing` | Product sizing row, `size_manufacturing_assets` JSON |
| `mfg_sales_order_lines.size_chart_revision` | AT-039 when orders exist |

Alembic: `f5b6c7d8e9f0_sizing_sec14.py`.

---

## sha256 verification (linked files with expected hash)

Verified at fetch when hash recorded (`verify_state=verified`). Mismatch → HTTP 409, `verify_state=mismatch`.

| Asset | Expected (prefix) | Role |
|-------|-------------------|------|
| HF-STD-002_R001.csv | d97b7e… | body standard |
| HF-SIZING_MEASUREMENT-DEFINITIONS_R001.json | 78b01d… | definitions |
| HF-APP-TSH-005_R002_ALL_SIZE-CHART-CUSTOMER_DRAFT.json | 0aeeb6… | public chart |
| Customer diagram PNGs | per handoff | public |
| D006 pattern/cut DXF (×18) | per handoff `size_to_manufacturing_assets` | internal |
| Forge Glow PNGs (×5) | per handoff `web_concept_artwork` | preview gallery |

Full audit: `POST /api/mfg/sizing/verify` (staff).

---

## Acceptance tests

| AT | Result | Evidence |
|----|--------|----------|
| AT-036 | **PASS** | `mfg_product_sizing` + chart asset key |
| AT-037 | **PASS** | `fit_code=ML`, gender label on API/chart |
| AT-038 | **PASS** | `GET /api/mfg/sizing/internal/HF-APP-TSH-005/size/{size}` → D006 net + cut keys |
| AT-039 | **NOT TESTED** | Column present; cart disabled |
| AT-041 | **PASS** | `GET …/preview/…/reconcile` → revision + sizes + body table present |
| AT-042 | **PASS** | Playwright screenshot 375px (see Dropbox attachment) |
| AT-048 | **PASS** | Internal size trace; not exposed on preview JSON |

---

## Mobile 375px

Screenshot: `CURSOR_TO_CLAUDE_TSH-005_MOBILE-375_2026-12-08.png` (Dropbox `Development Status/Cursor/`).

---

## Not done / limits

- No public storefront, SEO, or add-to-cart enablement  
- Not production-approved  
- D005 pattern/cut files intentionally omitted (superseded by D006 per handoff)  
- Trademark clearance for retail artwork still outstanding per handoff  

## Implementation paths

`backend/app/mfg/sizing.py`, `backend/app/routers/mfg_sizing.py`, `backend/app/templates/forge/sizing-chart.{js,css}`, `sizing-preview.*`, `products.js`, `registry.library` enrichment.
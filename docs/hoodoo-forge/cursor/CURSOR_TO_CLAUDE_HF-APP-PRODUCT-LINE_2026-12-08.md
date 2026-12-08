# Cursor → Claude: Apparel product line (45 products)

**Date:** 2026-12-08 (UTC)  
**Prompt:** `CURSOR_PROMPT_HF-APP-PRODUCT-LINE_2026-12-08.md`  
**Prerequisite:** Lifecycle prompt applied.

## Done

- **45/45** products synced via `sync_apparel_product_line()` (`seed_apparel_product_line.py`).
- Attributes: fit, sleeve construction/length, hem, pocket, collar options (TSH/JSY).
- **HF-APP-TSH-005** renamed *Men's Set-In Short Sleeve Shirt*; **INTAKE-APP-0003** archived (merge).
- **INTAKE-APP-0029** archived (Blunt collar merged onto TSH-001).
- **HF-APP-HDY-001** → *Men's Pullover Hoodie, Kangaroo Pocket, Raglan* + pocket note.
- **23** created as Concept provisional (**INTAKE-APP-0040**–**0062**, hoodies **0042**–**0044**); **22** updated in place.
- Fit counts: **27 Standard**, **18 Oversized Jersey**.
- Polos, SWTs, PNT, BRA, legacy tees untouched.

## Migration

`e6f7a8b9c0d1_apparel_line_attributes.py`

## Duplicates skipped

None reported on last sync (`skipped: []`).

## Caveats

- BATCH-02 later allocated permanent IDs on some intakes (0002, 0018, …); product line did not renumber IDs.
- Re-run sync is idempotent for names/attributes only.
# Hoodoo Forge Naming Standard — R001

**Status:** Approved by owner (Shannon Jardine), 2026-12-07  
**Canonical Dropbox:** `Development Status/HOODOO_FORGE_NAMING_STANDARD_R001.md`  
**Applies to:** Product IDs, product master folders, and all engineering/manufacturing files in Dropbox `Hoodoo Forge`.  
**Authority:** This standard replaces informal naming practice. It keeps the existing ID schema; it does not rename anything already issued.

---

## 1. Permanent product IDs

Format: `HF-<CATEGORY>-<TYPE>-<NNN>`

- `HF` — Hoodoo Forge.
- `<CATEGORY>` — product family: `APP` Apparel, `BAG` Bags and storage, `HAT` Headwear, `PRO` Protective, `PRT` Printed, `PWR` Powersports, `SKY` Skydiving.
- `<TYPE>` — product type within the category (e.g. `TSH`, `POL`, `SWT`, `JSY`, `GNT`).
- `<NNN>` — sequential number. It carries no meaning beyond order.

Rules:

1. **IDs are allocated only through the website database** (Cursor), which issues the UUID and production register entry. Nobody hand-edits the allocation register.
2. **An ID is permanent.** It is never reassigned, reused or repurposed, even if the product is cancelled.
3. **Unallocated IDs must not appear in file names.** Use `PROPOSED` only in a development folder name, never as if it were an issued ID.
4. **New ID rule — a different pattern set gets a new product ID.**
   - New ID: different pattern pieces or construction (e.g. short sleeve vs long sleeve set-in tee).
   - Not a new ID (variant): size, colour, artwork, customer branding, fabric colourway.

## 2. Product master folders

Folder name: `<ID> - <Product Name>` inside `Product Masters/<CATEGORY> - <Category Name>/`.

Standard subfolders (create only as needed):

`00_Product Specification`, `01_Sizing and Grading`, `02_Patterns`, `03_CLO3D`, `04_Artwork`, `05_Materials`, `06_Printing`, `07_Cutting`, `08_Sewing`, `09_Quality Control`, `10_Website Assets`, `11_Documents`, `12_Costing`, `13_Validation`, `14_Embroidery`, `15_Engraving`, `90_Legacy Sources`, `99_Archive`.

## 3. File names

Format: `<ID>_<STAGE>_<SIZE>_<DESCRIPTION>.<ext>`

Example: `HF-APP-TSH-005_D002_M_PATTERN-CUT.dxf`

- `<STAGE>`
  - `D###` — development iteration. Changes freely. Not a production approval.
  - `R###` — approved revision. Frozen once issued; changes require a new `R` number.
- `<SIZE>` — `XS`, `S`, `M`, `L`, `XL`, `2XL` … `7XL`, or `ALL` when the file covers every size.
- `<DESCRIPTION>` — upper case, hyphen-separated (e.g. `PATTERN-CUT`, `ARTWORK-TEMPLATE`, `BOM-PROPOSED`).
- Status words such as `PROPOSED` belong at the end of the description, not in the ID.

## 4. Preservation

- Legacy names (e.g. `HA-M-S-L-SET-…`, `SJ - MENS - POLO…`) stay unchanged inside `90_Legacy Sources`.
- Files carried forward from an intake folder keep their original `INTAKE-…` names so internal references (manifests, cut plans) remain valid. New work uses the permanent ID.
- Reorganisation is **copy-and-verify** (SHA-256), never move or delete. The source folder receives a superseded notice.
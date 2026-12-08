# Cursor prompt — rename product master folders to permanent IDs and fix all references

Owner request 2026-12-08: rename the product folders to their permanent IDs and fix everything that points at them. Follow both standing rules (`deploy-everything`, `claude-mailbox`). If they aren't installed yet, run `CURSOR_PROMPT_HF-STANDING-RULES_2026-12-08.md` first.

Root: `C:\Users\Shannon\Dropbox\Hoodoo Forge\Product Masters\APP - Apparel\`
Source of truth for IDs: `allocated_id` in `BATCH-01_HANDOFF.json` and `BATCH-02_HANDOFF.json` (mailbox).

## Safety (do not skip)
- **Never delete anything.** Anything you would delete goes into `APP - Apparel\_to_delete\<original folder name>\` instead. Shannon clears it by hand.
- Copy, verify, then move. Before moving a folder to `_to_delete`, check the file count and SHA-256 of every file in the target against the source.
- Do NOT touch `Manufacturing\Apparel\…` (legacy CLO originals), `C:\AI\Hoodoo-CLO3D\output\…` (Claude's dev projects), or the `HF-APP-TSH-001` D004 approved master.
- Only the 19 products in the table below are in scope, plus the report-only items in Step 5.

## Step 1 — rename / merge the 19 folders
| Key | Permanent ID | Current `_PENDING-ID` folder | Existing intake folder (merge in) | Target folder |
|---|---|---|---|---|
| `RAG-M-LS` | HF-APP-TSH-006 | `_PENDING-ID BATCH01-RAG-M-LS - Mens Raglan Long Sleeve Tee` | `—` | `HF-APP-TSH-006 - Mens Raglan Long Sleeve Tee` |
| `RAG-M-QRT` | HF-APP-TSH-007 | `_PENDING-ID BATCH01-RAG-M-QRT - Mens Raglan 3-4 Sleeve Tee` | `—` | `HF-APP-TSH-007 - Mens Raglan 3-4 Sleeve Tee` |
| `RAG-M-SS` | HF-APP-TSH-008 | `_PENDING-ID BATCH01-RAG-M-SS - Mens Raglan Short Sleeve Tee` | `—` | `HF-APP-TSH-008 - Mens Raglan Short Sleeve Tee` |
| `RAG-W-LS` | HF-APP-TSH-009 | `_PENDING-ID BATCH01-RAG-W-LS - Womens Raglan Long Sleeve Tee` | `—` | `HF-APP-TSH-009 - Womens Raglan Long Sleeve Tee` |
| `RAG-W-QRT` | HF-APP-TSH-010 | `_PENDING-ID BATCH01-RAG-W-QRT - Womens Raglan 3-4 Sleeve Tee` | `—` | `HF-APP-TSH-010 - Womens Raglan 3-4 Sleeve Tee` |
| `RAG-W-SS` | HF-APP-TSH-011 | `_PENDING-ID BATCH01-RAG-W-SS - Womens Raglan Short Sleeve Tee` | `—` | `HF-APP-TSH-011 - Womens Raglan Short Sleeve Tee` |
| `RAG-Y-LS` | HF-APP-TSH-012 | `_PENDING-ID BATCH01-RAG-Y-LS - Youth Raglan Long Sleeve Tee` | `—` | `HF-APP-TSH-012 - Youth Raglan Long Sleeve Tee` |
| `RAG-Y-QRT` | HF-APP-TSH-013 | `_PENDING-ID BATCH02-RAG-Y-QRT - Youth Raglan 3-4 Sleeve Tee` | `INTAKE-APP-0018 - Youth Raglan 3 4 Sleeve Tee` | `HF-APP-TSH-013 - Youth Raglan 3-4 Sleeve Tee` |
| `RAG-Y-SS` | HF-APP-TSH-014 | `_PENDING-ID BATCH02-RAG-Y-SS - Youth Raglan Short Sleeve Tee` | `INTAKE-APP-0019 - Youth Raglan Short Sleeve Tee` | `HF-APP-TSH-014 - Youth Raglan Short Sleeve Tee` |
| `SET-M-QRT` | HF-APP-TSH-015 | `_PENDING-ID BATCH02-SET-M-QRT - Mens Set-In 3-4 Sleeve Shirt` | `INTAKE-APP-0002 - Men's Set-In 3 4 Sleeve Shirt` | `HF-APP-TSH-015 - Mens Set-In 3-4 Sleeve Shirt` |
| `SET-K-SS` | HF-APP-TSH-016 | `_PENDING-ID BATCH02-SET-K-SS - Kids Set-In Short Sleeve Shirt` | `INTAKE-APP-0004 - Kids Set-In Short Sleeve Shirt` | `HF-APP-TSH-016 - Kids Set-In Short Sleeve Shirt` |
| `SET-K-QRT` | HF-APP-TSH-017 | `_PENDING-ID BATCH02-SET-K-QRT - Kids Set-In 3-4 Sleeve Shirt` | `INTAKE-APP-0005 - Kids Set-In 3 4 Sleeve Shirt` | `HF-APP-TSH-017 - Kids Set-In 3-4 Sleeve Shirt` |
| `SET-K-LS` | HF-APP-TSH-018 | `_PENDING-ID BATCH02-SET-K-LS - Kids Set-In Long Sleeve Shirt` | `INTAKE-APP-0006 - Kids Set-In Long Sleeve Shirt` | `HF-APP-TSH-018 - Kids Set-In Long Sleeve Shirt` |
| `SET-W-SS` | HF-APP-TSH-019 | `_PENDING-ID BATCH02-SET-W-SS - Womens Set-In Short Sleeve Shirt` | `INTAKE-APP-0007 - Women's Set-In Short Sleeve Shirt` | `HF-APP-TSH-019 - Womens Set-In Short Sleeve Shirt` |
| `SET-W-QRT` | HF-APP-TSH-020 | `_PENDING-ID BATCH02-SET-W-QRT - Womens Set-In 3-4 Sleeve Shirt` | `INTAKE-APP-0008 - Women's Set-In 3 4 Sleeve Shirt` | `HF-APP-TSH-020 - Womens Set-In 3-4 Sleeve Shirt` |
| `SET-W-LS` | HF-APP-TSH-021 | `_PENDING-ID BATCH02-SET-W-LS - Womens Set-In Long Sleeve Shirt` | `INTAKE-APP-0009 - Women's Set-In Long Sleeve Shirt` | `HF-APP-TSH-021 - Womens Set-In Long Sleeve Shirt` |
| `RAG-W-QRT-ST` | HF-APP-TSH-022 | `_PENDING-ID BATCH02-RAG-W-QRT-ST - Womens Raglan 3-4 Sleeve Shirt-Tail Tee` | `INTAKE-APP-0012 - Women's Raglan 3 4 Sleeve Shirt, Shirt-Tail Hem` | `HF-APP-TSH-022 - Womens Raglan 3-4 Sleeve Shirt-Tail Tee` |
| `HDY-W` | HF-APP-HDY-002 | `_PENDING-ID BATCH02-HDY-W - Womens Pullover Hoodie` | `INTAKE-APP-0043 - Women's Pullover Hoodie, Kangaroo Pocket, Set-In` | `HF-APP-HDY-002 - Womens Pullover Hoodie` |
| `HDY-Y` | HF-APP-HDY-003 | `_PENDING-ID BATCH02-HDY-Y - Youth Pullover Hoodie` | `INTAKE-APP-0044 - Youth Pullover Hoodie, Kangaroo Pocket, Set-In` | `HF-APP-HDY-003 - Youth Pullover Hoodie` |

For each row:
1. Create the target folder. If an intake folder is listed, use the intake folder's subfolder layout (`00_Product Specification`, `01_Sizing and Grading`, `04_Artwork`, `07_Cutting`, `10_Website Assets`, …) and copy its contents in first. Then copy the `_PENDING-ID` folder's contents in.
2. If the same filename exists in both: keep the `_PENDING-ID` (Claude) version in place. Put the intake version next to it with the suffix `__INTAKE` before the extension, and list it in the receipt.
3. Verify, then move both source folders into `_to_delete\`.

## Step 2 — rename files inside each target folder
- `PENDING-<KEY>_…` → `<PERMANENT-ID>_…` (example: `PENDING-SET-K-QRT_R001_ALL_SIZE-CHART-CUSTOMER_DRAFT.json` → `HF-APP-TSH-017_R001_ALL_SIZE-CHART-CUSTOMER_DRAFT.json`)
- `<KEY>_…` → `<PERMANENT-ID>_…` (example: `SET-K-QRT_D001_M_CUT-SA-QUARTER-INCH.dxf` → `HF-APP-TSH-017_D001_M_CUT-SA-QUARTER-INCH.dxf`; `SET-K-QRT_M_ART-DIPPER_SLV.svg` → `HF-APP-TSH-017_M_ART-DIPPER_SLV.svg`)
- Match keys longest first (`RAG-W-QRT-ST` before `RAG-W-QRT`) so `RAG-W-QRT-ST` files don't get the TSH-010 ID.

## Step 3 — fix file contents (text files only: .json .md .csv .svg)
- Replace `PENDING-<KEY>` with the permanent ID (for example `"product_id": "PENDING-SET-K-QRT"` → `"HF-APP-TSH-017"`).
- Replace any old file or folder names inside the text with the new names.
- Do not edit .dxf, .png or .zprj contents.

## Step 4 — fix every reference, re-seed, deploy
1. Recompute SHA-256 for every file in the 19 target folders.
2. In both handoff JSONs in the mailbox, update every `files[].name`, `files[].dropbox` and `files[].sha256` to the new names, paths and hashes. Set `id` to the permanent ID (drop the "PENDING" text). Keep `allocated_id` and `intake_id`.
3. Update the repo copies (`backend/data/cursor/BATCH-0x_HANDOFF.json`, `app/mfg/batch02.py`, and the BATCH-01 equivalent) and any DB rows (`mfg_product_sizing`, asset links, product-master folder paths) that store the old paths or hashes.
4. Re-run the BATCH-01 and BATCH-02 seeds (idempotent). Check that every public size chart and render URL resolves and the hashes verify on `/forge/preview/<ID>` for all 19.
5. Make sure the product-master folder process (ID request R004 / "create product master folders from production IDs") uses these target folders and does not create a second folder for any of the 19 IDs.
6. Commit, push, deploy.

## Step 5 — report only (do not change)
- `HF-APP-TSH-001` has two folders (`- Men's Set-In Long Sleeve Shirt` and `- Mens Classic Set-In Long Sleeve`). TSH-001 is the approved D004 master, so don't touch it. List the contents of both.
- `HF-APP-TSH-005` has two folders (`- Adult Classic Set-In Short Sleeve Crewneck Tee` and `- Men's Set-In Short Sleeve Shirt`). List the contents of both.
- `_PENDING-ID INTAKE-APP-0001 - Men's Classic Set-In Long Sleeve`: say whether it's TSH-001.
- Intake folders not merged in Step 1 (0021, 0022, 0040–0042, 0045–0062): leave them as they are. They are concepts with no CLO setup yet.

## Receipt
Write `CURSOR_TO_CLAUDE_HF-APP-ID-FOLDER-RENAME_2026-12-08.md` to the mailbox with:
- a table of all 19 products: old folder(s) → new folder, file count and hash-verified yes/no
- every `__INTAKE` conflict file
- what's now in `_to_delete`
- the DB and code references you updated, plus the commit hash and deploy confirmation
- the Step 5 findings

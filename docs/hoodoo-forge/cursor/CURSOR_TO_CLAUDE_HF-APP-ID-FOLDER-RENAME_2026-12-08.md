# Receipt — HF-APP-ID-FOLDER-RENAME (2026-12-08)

Standing rules in place (`deploy-everything`, `claude-mailbox`). Completed owner prompt: merge/rename 19 product master folders under `APP - Apparel`, refresh handoffs, re-seed, deploy.

### Re-run verification (2026-12-09 UTC)

Owner re-issued the same prompt; no duplicate work required. Checked: **0** active `_PENDING-ID BATCH*` folders at apparel root; **19/19** permanent target folders present; handoffs contain **no** `_PENDING-ID` paths; **19/19** DB `dropbox_path` values on new masters; sample public size charts (`TSH-006`, `TSH-015`, `HDY-002`) hash-verify via `sizing.fetch_asset`.

## Step 1–3 — folder rename (19 products)

| key | permanent ID | file count | hash verified |
|-----|----------------|------------|---------------|
| RAG-M-LS | HF-APP-TSH-006 | 20 | yes |
| RAG-M-QRT | HF-APP-TSH-007 | 18 | yes |
| RAG-M-SS | HF-APP-TSH-008 | 18 | yes |
| RAG-W-LS | HF-APP-TSH-009 | 22 | yes |
| RAG-W-QRT | HF-APP-TSH-010 | 18 | yes |
| RAG-W-SS | HF-APP-TSH-011 | 18 | yes |
| RAG-Y-LS | HF-APP-TSH-012 | 18 | yes |
| RAG-Y-QRT | HF-APP-TSH-013 | 18 | yes |
| RAG-Y-SS | HF-APP-TSH-014 | 27 | yes |
| SET-M-QRT | HF-APP-TSH-015 | 18 | yes |
| SET-K-SS | HF-APP-TSH-016 | 18 | yes |
| SET-K-QRT | HF-APP-TSH-017 | 18 | yes |
| SET-K-LS | HF-APP-TSH-018 | 18 | yes |
| SET-W-SS | HF-APP-TSH-019 | 18 | yes |
| SET-W-QRT | HF-APP-TSH-020 | 18 | yes |
| SET-W-LS | HF-APP-TSH-021 | 18 | yes |
| RAG-W-QRT-ST | HF-APP-TSH-022 | 18 | yes |
| HDY-W | HF-APP-HDY-002 | 26 | yes |
| HDY-Y | HF-APP-HDY-003 | 26 | yes |

Each row: `_PENDING-ID BATCH…` folder (and listed `INTAKE-APP-*` where applicable) merged into `HF-APP-* - …` target; filenames rewritten to permanent ID prefixes; text assets (`.json` / `.md` / `.csv` / `.svg`) updated. Sources moved under `_to_delete/` (never deleted).

### `__INTAKE` conflict files

None found in final target trees (no duplicate basename required a `__INTAKE` suffix after pending-over-intake merge).

### `_to_delete` (representative)

Original `_PENDING-ID BATCH01/02-*` folders, merged `INTAKE-APP-0002` … `0044` listed in the prompt, plus archived `HF-APP-*__INCOMPLETE-*` recovery folders from interrupted merges. Shannon to clear manually.

## Step 4 — repo / DB

- **Handoffs:** `BATCH-01_HANDOFF.json` / `BATCH-02_HANDOFF.json` — all `files[]` names, Dropbox paths, `sha256`, and `id` updated for the 19 keys; `allocated_id` / `intake_id` kept.
- **SHA allow-list:** `batch01.HANDOFF_SHA256_ALLOWED` → `85f49f94…`; `batch02.HANDOFF_SHA256_ALLOWED` → `cfb36a1d…`.
- **Tooling:** `backend/scripts/rename_apparel_product_master_folders.py` (Dropbox merge/rename); `build_batch02_handoff.py` resolves permanent-ID folders.
- **Seeds:** `seed_batch01_raglans.py` and `seed_batch02_products.py` re-run idempotently on dev API (sizing + `mfg_products.dropbox_path` linked to new roots).

## Step 5 — report only

- **HF-APP-TSH-001:** two folders remain untouched — `HF-APP-TSH-001 - Men's Set-In Long Sleeve Shirt` (empty listing via API) and `HF-APP-TSH-001 - Mens Classic Set-In Long Sleeve` (full D004 approved master tree).
- **HF-APP-TSH-005:** two folders — `HF-APP-TSH-005 - Adult Classic Set-In Short Sleeve Crewneck Tee` and `HF-APP-TSH-005 - Men's Set-In Short Sleeve Shirt` (list separately in Dropbox; not modified).
- **`_PENDING-ID INTAKE-APP-0001 - Men's Classic Set-In Long Sleeve`:** provisional intake aligned with TSH-001 product family; not the D004 master folder — left unchanged.
- Other intakes (0021, 0022, 0040–0042, 0045–0062): untouched per prompt.

## Git / deploy

- **Branch:** `cursor/forge-lifecycle-stages`
- **Commits:** `5e77116` (folder rename + handoffs + rename script), `77c0733` (receipt), `c0d8a3e` (BATCH-01 `link_handoff_dropbox` on seed — **deployed tip**)
- **Deploy:** `tools/forge-deploy/deploy.sh cursor/forge-lifecycle-stages` — running `BUILD_COMMIT` `c0d8a3eb324cfd9305f3f8e66488c441c2b95d97`; smoke + browser smoke OK (2026-12-09 UTC).
- **DB:** 19/19 permanent IDs in scope have `mfg_products.dropbox_path` under the new `HF-APP-* - …` master folders; BATCH-01/02 seeds re-run with updated handoff SHA allow-lists.
# Receipt — HF-STANDING-RULES (2026-12-08)

## Standing Cursor rules installed

| File | Status |
|------|--------|
| `.cursor/rules/deploy-everything.mdc` | Created (`alwaysApply: true`) |
| `.cursor/rules/claude-mailbox.mdc` | Created (`alwaysApply: true`) |

Existing `.cursor/rules/forge-deployment.mdc` (owner authorization + `deploy.sh` procedure) remains in place alongside these rules.

## Git

- **Branch:** `cursor/forge-lifecycle-stages`
- **Rules commit:** `753f310e3d060b680dfe25b8048cf5725992d183`
- **Prior BATCH-01 handoff / allocated_id sync:** `f2f0e4a`

## BATCH-02 catch-up (mailbox)

Uploaded to `Development Status/Cursor/`:

- `CURSOR_TO_CLAUDE_BATCH-02_PRODUCT-PAGES_COMPLETION_2026-12-08.md`
- `BATCH-01_HANDOFF.json` — every product has `allocated_id` by `key`
- `BATCH-02_HANDOFF.json` — every product has `allocated_id` by `key`

### BATCH-02 key → permanent ID

| key | allocated_id |
|-----|----------------|
| RAG-Y-QRT | HF-APP-TSH-013 |
| RAG-Y-SS | HF-APP-TSH-014 |
| SET-M-QRT | HF-APP-TSH-015 |
| SET-K-SS | HF-APP-TSH-016 |
| SET-K-QRT | HF-APP-TSH-017 |
| SET-K-LS | HF-APP-TSH-018 |
| SET-W-SS | HF-APP-TSH-019 |
| SET-W-QRT | HF-APP-TSH-020 |
| SET-W-LS | HF-APP-TSH-021 |
| RAG-W-QRT-ST | HF-APP-TSH-022 |
| HDY-W | HF-APP-HDY-002 |
| HDY-Y | HF-APP-HDY-003 |

## Deploy / verification

- **Deployed:** forge.hoodooak.com via `tools/forge-deploy/deploy.sh cursor/forge-lifecycle-stages` (see deploy report commit / `BUILD_COMMIT` after run).
- **Verified:** API health and deployed commit match branch tip post-deploy.
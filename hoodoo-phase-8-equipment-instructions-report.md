# Hoodoo Phase 8 — equipment and manufacturing instructions

Recorded 30 November 2026. Not deployed.

## Implemented

- Equipment records for sewing, embroidery, laser, screen printing, sublimation, heat press, cutting, and shop tools. Status starts as unknown. No machine specifications were invented.
- Capabilities keep manufacturer-stated values and verified values separate. A blank value is not configured.
- Settings, instructions, and routes use draft and approved revisions. An approved revision can only move to superseded. A new draft is required for a change.
- Maintenance schedules and history. Recording an interval does not mark equipment safe or in service.
- Ordered instruction steps can be reordered. Routes can name parallel groups.
- A traveler PDF prints from an approved route and states that printing it does not create a production order.
- Product dashboards count manufacturing operations from routes. Zero means no operations exist.

## Tests

`tests/test_mfg_equipment.py` passed, and the full disposable suite passed with 23 tests. Covered customer denial, unset capability, maintenance not changing safety, step reorder, traveler refusal before approval, and the traveler PDF.

## Limitations

The equipment screen explains the rules and does not yet edit every field in the browser. Browser automation was not run. Photos, manuals, and Dropbox folder uploads for equipment were not added in this phase. Safe operating values still have to be entered by the owner.

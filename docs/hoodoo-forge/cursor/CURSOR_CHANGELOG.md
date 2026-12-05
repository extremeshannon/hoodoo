# Cursor changelog

## 2026-12-04

- Confirmed live posts from `forge-agent-51982cd23578`. No second credential was created and none was revoked.
- Added the staff Forge home. It links to Forge Monitor and the existing manufacturing pages. Modules without a working screen stay not available.
- Stated equipment facts are shown as notes, not as library rows and not as costs.
- Disposable suite: 56 passed on `127.0.0.1:5437`. Production database was not used for tests.
- Alert id plus message is now an idempotent retry. Every reported severity is counted. The primary card stays on HOODOO-NORTH, and a task is current, last known, idle, or unknown.
- Staff pages `/forge/vault`, `/forge/materials`, and `/forge/equipment` read the existing manufacturing records. Missing cost, stock, Ruida model, and heat-transfer specs stay unknown. No equipment rows were inserted.
- Staff pages for Config, Fit, Flow, Approve, Cost, and QC read stored rows. Unknown costs stay not configured. Forge Stitch stays planned and does not create Wilcom jobs. Disposable suite: 58 passed on `127.0.0.1:5437`.
- Forge Connect is a staff page with no jobs and a draft job contract for Claude. No connector write route was added. Stored patterns are readable and are not approved by that page.
- The development worker resumed on the same branch after the Connect deploy. Staff pages `/forge/suppliers` and `/forge/requirements` read stored rows. Missing supplier contact stays not recorded. Requirement statuses do not become a completion percentage.

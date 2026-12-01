# Known issues

## Live and accepted

- The public storefront, live card payments, carrier billing, and outbound email are off on purpose.
- Alaska has no shipping rate until one is entered. The system does not borrow a lower-48 price.
- No GLB or CLO3D garment asset is loaded. Configurator publishing stays off.
- No work centers, locations, materials, thread, patterns, BOMs, or cost snapshots are recorded in production.
- Designs navigation is disabled. Customer artwork stays on the branding customer.
- The manufacturing page header requests `/api/catalog` (401) and a missing `tee-premium.jpg` (404). The manufacturing modules themselves load.
- Offline backup recovery-key copies are unconfirmed.
- Camera scanning, Bluetooth scanners, USB scanners, and thermal printers were not used.

## Fixed on `cursor/phase-16`, not deployed

- Product metrics that had no linked material or thread showed 0. They now say not configured.
- Reconciliation reported manufacturing on-hand as 0 when nothing was linked.
- A duplicate lot-inspection function was defined twice.
- The shop-floor code field ignored Enter, so a keyboard-wedge scanner could not submit.
- Instructions was a disabled navigation item even though instruction records exist. The list route was also shadowed by the equipment id route.
- There was no owner setup page.

## Not a production defect

Browser and workflow numbers that mention invoices, inventory value, or a "Chain" product came from the disposable database. Production inventory is still 229 shop units and an empty manufacturing ledger.

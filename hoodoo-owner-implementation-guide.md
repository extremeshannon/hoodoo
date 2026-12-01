# Owner implementation guide

The Owner setup page on `cursor/phase-16` reads the database and links to the module where the work is done. It is not deployed yet. The counts below were read from production on 30 November 2026.

Enter records in this order. A later step depends on the earlier one.

1. Business identity and users. Staff accounts already exist. Add only the people who need manufacturing access.
2. Storage locations. Production count: 0. Not configured.
3. Suppliers. Production count: 0. Not configured.
4. Materials, then thread. Both counts are 0.
5. Equipment, then work centers. Both counts are 0. Do not invent machine settings.
6. Opening inventory through receiving. Manufacturing inventory items: 0. Leave the 229 shop units where they are.
7. Branding customers. Production count: 2. Alaska Skydive Center and Hoodoo AK already have Dropbox folders. New customers get a folder when they are saved.
8. Product specifications. 17 manufacturing products exist. Open each product and use its existing development checklist. There are 969 requirement rows. Do not mark one complete unless the work is done.
9. Patterns, instructions, and bills of materials. Production counts are 0.
10. Labor rates, machine rates, and a cost snapshot. Cost snapshots: 0. Unknown cost stays unknown.
11. Quality requirements. Add them on the product checklist or on a production order. No inspection tolerances were invented.
12. Approve a product release only after that product's checklist is actually complete. Releases: 0.
13. Configurator assets. Count: 0. Export the real garment files before attaching them.
14. Store listings. Count: 0. A listing can stay draft. The public storefront is off.
15. External services. Stripe is not configured. Carrier billing is not configured. Email is the sink. Leave them off until credentials and a separate approval exist.
16. Backup. The latest verified generation is `HAK-20261130T152709`. Copy the recovery key offline and confirm that copy. The fingerprint is `1b2154d6bc1182a6`.

## Hardware still to try by hand

These were not tested on a device.

- iPhone camera: open Shop floor, allow the camera if a later build offers it, and scan a printed work-order code. This build uses typed codes and keyboard input.
- iPad camera: same check, in landscape and portrait.
- Bluetooth scanner: pair it as a keyboard, focus the shop-floor code field, and scan. The field submits when the scanner sends Enter.
- USB scanner: same keyboard-wedge check on a desktop.
- PDF labels: use the label PDF link and print from the browser to a normal printer.
- ZPL: download the ZPL file and send it to the printer with that printer's own utility. No printer model is assumed.

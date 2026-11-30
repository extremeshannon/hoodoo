# Owner configuration checklist

Prepared 30 November 2026. None of these items were guessed or filled in.

## Still outstanding from earlier phases

- Put an offline copy of the backup recovery key on an encrypted USB and in a password manager. The export script is `ops/export-backup-recovery-key.sh`. It prints the key. Run it yourself, store the line, then clear the terminal. Fingerprint `1b2154d6bc1182a6`. The key file stays outside git.
- Do not mark checklist rows complete or approve a product for production only because a shop listing exists. The approved waiver set from 30 November 2026 remains the only waiver.

## Phases 6–10

These are deployed. Shop prices and shop inventory were not copied into the manufacturing ledger.

## Before any production deploy of Phases 11–15

- Authorize that deploy separately. The code is on `cursor/phases-11-15` and is not loaded in `hoodoo_api`.
- Decide whether unrelated embroidery, screen-print, and 3D working-tree files stay uncommitted.
- Approve a fresh verified backup immediately before the API recreate.
- Leave the public storefront, live card payments, carrier billing, and outbound email off until each one is authorized on its own.

## Inventory and purchasing

- Enter real storage locations. None were seeded.
- Enter opening quantities and unit costs from a count, or leave cost unknown. Do not treat a blank cost as zero.
- Choose reorder levels and preferred suppliers when you want recommendations. Draft purchase orders are not transmitted.
- Leave existing shop products on the retail stock source unless you explicitly approve a copy into the ledger.

## Sales and payments

- Add tax jurisdictions and rates you want to charge. A missing rule blocks an issued invoice. Alaska is not assumed to be tax-free.
- Record customer exemptions where they exist.
- Leave the customer portal disabled until you want customers to see quotes.
- Provide Stripe test keys only when you want a sandbox. Live keys are a later decision. Do not send card numbers to this application.
- Set `HOODOO_PAYMENT_WEBHOOK_SECRET` only when the provider webhook is real.

## Equipment, BOM, and cost

- Add machines you own. Leave manufacturer and verified capability fields blank until you have the source.
- Do not approve a machine setting unless the shop has validated it.
- Add labor rates before expecting a known unit cost. A missing rate stays unknown.
- Approve BOM and instruction revisions only for products you have reviewed.
- Price changes to the shop require a separate approval. The costing preview does not write them.

## Configurator

- Supply CLO3D or GLB assets, textures, UV maps, and slot names before expecting a 3D product.
- Choose which materials a customer may select.
- Provide measurement ranges. The module will not invent a size chart.
- Public publishing stays off until you authorize a specific product and the software is changed to allow that approval.

## Explicitly not in this deployment

- No real invoices, purchase orders, or payments are sent.
- No production inventory or materials were created.
- Phases 11 through 15 remain future work: public checkout, production orders, shipping, reporting, and shop-floor scanning.

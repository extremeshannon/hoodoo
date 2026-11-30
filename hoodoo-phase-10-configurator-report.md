# Hoodoo Phase 10 — configurator framework

Recorded 30 November 2026. Not deployed. The existing shop configurator was not replaced.

## Implemented

- A manufacturing configurator record can be attached to one product in mode `full_3d`, `flat_2d`, `options`, or `quote_only`.
- New records are created unpublished. The publish route always returns 409. Public publishing stays off.
- An asset without a file URI is stored as `missing` and is not treated as a loaded model. No GLB, GLTF, texture, or CLO3D file was added.
- A panel requires a material slot. The service does not invent geometry.
- Option rules reject incompatible selections. The price route ignores a client-submitted price and calculates the total on the server.
- A quote-only configuration, or one without a base price, is `quote_required`. Its quote is created without a priced line. Unknown price is not stored as zero.
- Saved designs are isolated by customer. An approved design cannot be edited. Measurements are isolated by customer. A note containing a script tag is rejected.
- The manufacturing specification reports missing data. `production_ready` stays false without an approved GLB, when the mode is full 3D, and without approval. Saving a design or adding it to a quote does not consume inventory.
- The product dashboard metric shows `not_configured` until a configurator record exists. A configured product shows its mode and `unpublished`.
- The manufacturing page explains that publishing is off and that the shop photo and option panel remain the fallback.

## Tests

Full disposable suite after this phase: 26 passed, including `tests/test_mfg_configurator.py` and `tests/test_mfg_phase_chain.py`. Shop `base_price` and variant inventory were compared before and after and were unchanged.

A receipt that omits its own unit cost now uses the purchase-order unit price. Before this correction, the omitted field was posted as an unknown cost even when the order line had a price.

## What still needs owner-supplied data

- CLO3D source projects, approved GLB or GLTF exports, UV maps, textures, and named material slots for each garment.
- Product panel maps that correspond to those slots.
- Approved display colors and customer-selectable materials. Screen color is not a physical color match.
- Measurement ranges and diagrams. The module stores a profile. It does not generate a pattern.
- Decoration-zone dimensions and thread sequences for production.
- A decision to publish any product. The software will keep refusing until that authorization is implemented as an explicit change.

## Limitations

There is no new WebGL viewer in this phase. Rotate, zoom, pan, and mobile touch remain in the existing shop configurator, which was left in place. Browser automation was not run. Dropbox equipment and configurator folder creation was not added. Customer portal access to designs stays behind the existing disabled portal.

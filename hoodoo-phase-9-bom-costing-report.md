# Hoodoo Phase 9 — bills of materials and costing

Recorded 30 November 2026. Not deployed.

## Implemented

- A product BOM has draft revisions and lines for inventory items or subassemblies.
- A line that would cycle back to a parent product is rejected.
- Waste is a configured rate. Consumption is not inferred from pattern filenames.
- Cost snapshots store material, labor, and setup. Setup is the labor rate times setup minutes, then the total is divided by the batch quantity.
- If a material has no known average cost, or no labor rate is selected, the snapshot state is unknown and the unit cost is null. Unknown is not stored as zero.
- Availability sums shared material lines once and reports a shortage separately from incoming stock.
- The price preview shows markup and gross margin as different ratios. It does not write shop prices. The test compared every shop `base_price` before and after.

## Tests

Full disposable suite: 24 passed, including `tests/test_mfg_costing.py`. The worked example is 2 units plus 10 percent waste, batch of 5, material cost 2.00, 30 minutes labor and 60 minutes setup at 30.00 per hour. Material is 22.0000 and unit cost is 13.4000.

## Limitations

There is no geometric fabric-consumption engine. Multi-level cost rollup of a subassembly is marked unknown until that subassembly has its own known snapshot. Overhead, machine rates, and price updates still need owner configuration. Browser automation was not run. Customer access to cost endpoints is denied by the manufacturing permission check.

# Release candidate decisions for Shannon

1. Confirm that Package 004 uses the archive as the index for its three duplicate screens, and that the loose Receiving/Supplier Management design governs Receiving only. The evidence below shows that the disputed duplicates have identical pixels. Purchasing remains on its own archived Purchase Orders reference. Sending stays disabled.
2. Approve or defer the exact standalone Package 009 Application Status reference identified below. Confirm placement and data ownership in the existing Monitor navigation if approving it. Command and Watchdog remain suspended.
3. When Claude supplies the UPC manufacturing model, review its identity, real shell/cuff/binding mapping and artwork UV regions. Confirm the production model and the applicable authenticated visuals before presenting them to customers. Garment acceptance is separate.
4. Review the authenticated staging captures and approve or return the visual discrepancies in the release report. Deployment authorization is a separate decision after any remaining release gates are closed.

## Package 004

The archive `Hoodoo_Forge_UI_Package_004.zip` is Dropbox revision `661e48b97a5fa9ccd9c41`, modified 2026-12-05 15:21:22 UTC. Its README calls the references recovered, gives no verified approval order, and identifies Receiving and Suppliers as missing from the archive. The observed Dropbox version history contained one revision for each file.

| Loose file and Dropbox revision | Archive member | Comparison |
| --- | --- | --- |
| `Inventory_Item.png` · `661dce3ee3bfd9ccd9c41` (06:13:25 UTC) | `Mockups/Inventory item.png` | Byte-identical. Same SHA-256 prefix `9db670b7f8dd`. |
| `Material_Rolls.png` · `661dce3cd2f389ccd9c41` (06:13:22 UTC) | `Mockups/Roll lot color.png` | Byte-identical. Same SHA-256 prefix `e524ee33fb85`. |
| `Stock_Movements.png` · `661dce3dd43a59ccd9c41` (06:13:23 UTC) | `Mockups/Stock movements.png` | Byte-identical. Same SHA-256 prefix `91659c6746cf`. |
| `Receiving_Suppliers.png` · `661dce3ff114e9ccd9c41` (06:13:26 UTC) | No duplicate. Closest linked workflow is `Mockups/Purchase orders.png`. | Receiving shows receipts, supplier metrics, received lots and inspections. Purchase Orders shows order progress, spend, order lines, supplier context and related product use. Its email action is outside this release. |

Use the archive filenames as the shared index, retain the distinct loose Receiving design as a separate reference, and use the archived Purchase Orders design for Purchasing. The mockups do not authorize operational actions or fabricate data. The recommendation does not establish design approval.

## Package 009

The exact item requiring approval is `Mockups/Application status - approval unverified.png` inside `Hoodoo_Forge_UI_Package_009.zip`, Dropbox revision `661e48dad0f539ccd9c41`, modified 2026-12-05 15:21:57 UTC. The PNG SHA-256 is `ec152f02463f163aafeef4f0343d136788465915a0cd60e805376fdada71717a`. The archive README also identifies the approval order as unverified. Confirm this exact image and the intended Monitor destination before implementing it.

Package 006 Approved R2 continues to govern HF-006-02 through HF-006-07. It was not replaced.

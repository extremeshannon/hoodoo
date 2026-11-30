# Owner onboarding guide

Enter real Hoodoo records in this order. Each step depends on the ones above it. Do not invent a value to make a screen look finished. Leave a field blank when the fact is not known.

1. Business identity and the addresses customers should see. The storefront stays off until you authorize it.
2. User accounts. Give shop-floor people only the job they do. Do not give them cost or admin rights.
3. Storage locations you actually use. None were seeded.
4. Equipment you own. Leave specifications blank until you have the manual or a verified measurement.
5. Suppliers and the contacts who take orders.
6. Materials. One record per material you buy, linked to that supplier.
7. Thread manufacturers and the color numbers you stock. A missing color is not zero.
8. Opening inventory from a count. Enter a unit cost only when you know it.
9. Fabric rolls and dye lots for the rolls you have on hand. Print a label after the roll exists.
10. Customer branding records and the artwork those customers are allowed to use.
11. Product photographs for the customer-facing listing. These can differ from the manufacturing specification.
12. Product development checklist assignments. Do not mark a row complete because a shop listing exists.
13. CLO3D projects, stored in Dropbox. They are not customer downloads.
14. Pattern files and approved revisions.
15. LightBurn files linked to the cutting layout, not guessed from a file name.
16. Material specifications and which pattern pieces use them.
17. Manufacturing instructions, approved only after someone has used them.
18. Equipment settings the shop has verified. A blank setting is not a safe default.
19. Bills of materials, including waste only where you have a figure.
20. Labor rates by the work you want costed.
21. Machine rates, only where you want them in the cost.
22. Overhead, without double-counting an amount already in the labor or machine rate.
23. A cost calculation. If a rate or a material cost is missing, the result stays unknown.
24. Inspection names you actually use. Do not type a tolerance you have not chosen.
25. Manufacturing release approval for a product whose pattern, BOM, and instructions are the ones you want pinned.
26. Configurator assets: GLB or GLTF, textures, and the material-slot names on that file.
27. A listing, then an explicit publish. Publishing does not open the public website.
28. Tax jurisdictions and rates. A missing rule blocks an issued invoice.
29. Payment methods. Live cards wait for a provider account. Do not type card numbers into Hoodoo.
30. Shipping zones and the rate you want to charge. An empty Alaska zone stays not configured.
31. Label size and whether you will print PDF or ZPL. The software does not assume a printer model.
32. A phone or scanner on the shop-floor page. The person must already be signed in. The code does not log them in.
33. Offline copies of the backup recovery key. Fingerprint `1b2154d6bc1182a6`. Run `ops/export-backup-recovery-key.sh` yourself, store the line, then clear the terminal.

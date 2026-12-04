# Forge Stitch (planned)

Updated 2026-12-04 by Cursor. **Planned module only — not operational.** Do not present Forge Stitch as live on the website, in Monitor, or in staff home. No embroidery UI, Wilcom connector, prices, stitch counts, hoop sizes, thread brands, or license details are defined here.

| Field | Value |
| --- | --- |
| Stable internal id | `forge_stitch` (website/docs). Dropbox `Modules\\MODULE_REGISTRY.md` may list `forge.stitch` — same planned module. |
| Display name | Forge Stitch |
| Dependency | Wilcom EmbroideryStudio (manufacturing workstation) |
| Website status | Not available / planned |
| API surface today | None for Stitch. Future jobs would use the existing `/api/v1/forge` architecture |

## Purpose

Forge Stitch is the Hoodoo Forge embroidery manufacturing module. It covers customer embroidery ordering through production, quality control, and repeat orders, with Wilcom EmbroideryStudio as the digitizing and machine-file toolchain on the manufacturing computer.

Embroidery may be offered as:

- a standalone embroidery service, or
- an additional operation on Hoodoo apparel, skydiving suits, Ultimate Paw Covers (snowmachine handlebar gauntlets, not pets), and other manufactured products.

## Planned website capabilities

Roadmap only. Nothing below is shipped as Forge Stitch.

- Customer embroidery ordering
- Customer-supplied garments and Hoodoo-supplied products
- Artwork uploads
- Garment placement selection
- Embroidery dimensions
- Thread color selection
- Quantity and personalization rosters
- Digitizing charges and configurable stitch-based pricing (owner-configured later; no figures invented here)
- Customer approval sheets and revision-bound approvals
- Embroidery design library
- Native EMB master storage
- Machine-specific file storage
- Embroidery machine and hoop profiles
- Thread, backing, topping, needle, and consumable inventory
- Embroidery production tech packs
- First-piece sew-out inspection
- Production release and quality control
- Repeat orders using previously approved embroidery designs
- Customer ownership and access controls
- Digital operator views suitable for iPad use

## Integration points (planned)

Reuse existing Forge modules when they exist; do not invent parallel systems.

| Module | Role for Stitch |
| --- | --- |
| Forge Vault | Store artwork, EMB masters, machine files, approval sheets, tech packs |
| Materials | Thread, backing, topping, needles, consumables |
| Equipment | Embroidery machines and hoop profiles |
| Config | Placement options, pricing rules, product/operation flags |
| Cost | Digitizing charges and stitch-based pricing once owner values exist |
| Flow | Production stages from order through sew-out and release |
| Approve | Customer approval sheets; revision-bound approvals |
| Docs | Tech packs and operator-facing documents |
| QC | First-piece sew-out inspection and production QC |
| Monitor | Workstation visibility for embroidery work (same `/api/v1/forge` ingest patterns) |

Future Wilcom connector jobs would go through the existing `/api/v1/forge` architecture. Versioned job contracts are TBD with Claude. No production Wilcom credentials belong in Dropbox, Git, or these docs.

## Related legacy shop tooling (evaluate later)

Existing storefront/staff decoration tooling such as `embroidery.html` and related embroidery job models may be useful input when Stitch is designed. They are **not** Forge Stitch and do **not** mean Stitch is complete. Treat them as legacy shop tooling to evaluate later against the Vault/Materials/Equipment architecture.

## Data domains

### Reuse (prefer existing Forge / manufacturing domains)

- Product and order linkage (standalone embroidery vs operation on apparel, suits, Ultimate Paw Covers, other goods)
- Customer account ownership and access controls
- File vault stages already in use (Production, In Work, Archive) — no second vault
- Materials / consumable inventory patterns
- Equipment library patterns for machines and accessories
- Approval and revision workflows when Approve exists
- QC inspection records when QC exists
- Cost configuration hooks when Cost exists (no prices invented here)
- Forge agent auth patterns for any future connector (same style as Monitor: bearer credential per agent, no secrets in Dropbox)

### Add later (Stitch-specific; schemas TBD)

- Embroidery design library entries (customer-owned and shop library)
- Native EMB master references and machine-specific derivative file references
- Placement, dimension, and thread-color selections on an embroidery order line
- Personalization roster rows
- Digitizing charge and stitch-based pricing configuration (owner-supplied values only)
- Machine and hoop profile records tied to Equipment
- Sew-out / first-piece inspection results specific to embroidery
- Operator view state suitable for tablet use

Do not invent stitch counts, hoop sizes, thread brands, machine model lists, or Wilcom license details in documentation or code until the owner supplies them.

## Claude coordination notes

### Contract note (Claude-facing)

Status: **planned**. No live Stitch endpoints. No production credentials for Wilcom or Stitch agents.

Proposed future job types for a Wilcom connector (names provisional; versioned contracts TBD with Claude):

| Proposed job type | Intent |
| --- | --- |
| `stitch.artwork.ingest` | Accept customer or staff artwork into Vault for digitizing |
| `stitch.design.digitize` | Request / report digitizing work in EmbroideryStudio |
| `stitch.emb.store` | Store or refresh the native EMB master in Vault |
| `stitch.machine_file.export` | Export machine-specific files for a chosen machine/hoop profile |
| `stitch.approval.sheet` | Produce or update a customer approval sheet bound to a design revision |
| `stitch.techpack.render` | Produce an embroidery production tech pack |
| `stitch.sewout.record` | Record first-piece sew-out inspection outcome |
| `stitch.production.release` | Signal production release after QC gates |
| `stitch.repeat.reuse` | Resolve a previously approved design for a repeat order |

Rules for later implementation:

- Reuse forge agent auth patterns (bearer `hfm_…` style credentials, agent id match, no secrets in Dropbox or Git).
- Post through `/api/v1/forge` (or a clearly versioned extension under that tree) — do not invent a parallel public API.
- Versioned request/response contracts are **TBD with Claude** before any connector is built.
- Command pull remains off unless the owner explicitly changes that policy for a future connector.
- Cursor documents live only under `Development Status\Cursor\` (and mirrored copies). Do not overwrite Claude’s reports or the master roadmap; append Stitch sections only.

### EMB and machine files

- Treat native **EMB** as the master design format for Stitch.
- Machine-specific files are derivatives stored alongside the master, keyed to equipment/hoop profiles when those exist.
- Do not invent file naming schemes, stitch counts, or machine specs in docs. Coordinate path and metadata rules with Vault when Vault work lands.

## Non-goals for this documentation pass

- No backend application code, templates, migrations, nginx, DNS, or production changes
- No containers recreated
- No commit or push from this documentation task
- No competition with the active dashboard worker implementing Vault / Materials / Equipment

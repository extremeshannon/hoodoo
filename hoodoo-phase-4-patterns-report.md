# Hoodoo Phase 4 pattern library

Recorded 30 November 2026. Phase 3B stayed in place. `hoodoo_db` was not recreated.

## Production

| Item | Result |
|---|---|
| Alembic revision | `c4e8b2a71d09` |
| Shop products | 17 |
| Manufacturing products | 17 |
| Retail associations | 17 |
| Manufacturing variants | 15 |
| Checklist rows | 969, all still `not_started` |
| Pattern records created for the live catalog | 0 |
| Automated tests | 17 passed on disposable Postgres port 5437 |
| Backup generation still current | `HAK-20261130T101016` |
| Offline recovery-key copies | Still unconfirmed. Fingerprint `1b2154d6bc1182a6`. |

Ultimate Paw Cover Pro shop inventory is unchanged: 18, 24, 12, 9, 7, 5.

## Product folders

The 17 proposed paths still matched the Phase 3B report. Each folder was created with the existing product template. A second create for Hoodoo Premium Tee returned 200 and kept the same Dropbox id. Existing Dropbox files were not moved, renamed, or deleted.

All 17 products now store a Dropbox id beginning `id:`.

Checklist process assignments were not applied. They remain available for the owner to approve or change in the product screen.

## Pattern library

Patterns are in the Manufacturing navigation and at `/manufacturing#patterns/{id}`. A product dashboard pattern summary opens that product's pattern list. A variant row opens patterns for that variant. Search accepts product, variant, size, status, and text.

A pattern can be linked to more than one product or variant. Its files stay in the existing manufacturing file library. Suggested Dropbox directories, used when a file is attached, are the product template paths:

- CLO3D project, garment, and material files: `03 - CLO3D/Project Files`
- DXF, SVG, and PDF patterns: `04 - Patterns/Master Patterns`, or `04 - Patterns/Graded Patterns` for a graded pattern
- LightBurn files: `05 - Cutting/Cut Files`
- Layouts and nesting files: `05 - Cutting/Markers`
- Photographs and previews: `16 - Photography & Marketing`
- Drawings and size charts: `01 - Product Specifications`
- AI and EPS artwork: `02 - Artwork & Branding/Native Design Files`

Attaching a file does not approve the pattern. An approved revision is immutable. A later change opens a new draft and copies the pieces and pinned file versions. The approved revision keeps the previous piece text and file versions.

Unset piece measurements, seam allowances, cut quantities, and material references stay "Not configured". No geometric grading engine and no automatic nesting calculation were added. Grading stores the files produced elsewhere.

SVG previews are sanitized. PDF and image bytes are served as previews. A DXF preview is returned only when the file contains readable line geometry. CLO3D and LightBurn files are not edited in the browser.

A changed source file flags dependent relations for review in `mfg_file_review_flags`. The relation row itself stays immutable. Approved file versions are not replaced or approved automatically, and manufacturing releases are not cleared.

## Hourly synchronization

The timer fired at 30 November 2026 20:00 UTC. The service exited 0. The run status is `succeeded`: 0 linked, 0 renamed, 0 drafts, 11 missing counts from deleted Dropbox entries seen in the listing. Stored remote file rows are 0. The product folders were not deleted. The next run is 21:00 UTC.

## Not done in this phase

- No live product has a pattern, piece, or cutting layout yet.
- Process checklist assignments are still a preview.
- Material and thread libraries remain Phase 5. Pattern pieces store an optional material reference with no material record behind it.
- Offline recovery-key copies are still unconfirmed.

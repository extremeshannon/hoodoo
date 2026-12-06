# Apparel migration manifest contract R001

HF-STD-001 R001 governs this integration. The migration seeds the exact published JSON (SHA-256 `b50c7e0f0473489279f491023204e31aaa57cbd0c602d367c387d2e1d2e56d3d`). The Dropbox standard and apparel development directive are the source documents. The operational database allocates IDs. Reserve production allocation for the authorized release and use the shared Apparel Migration directory for handoffs.

## 01 Intake and 02 ID Allocation

Review the versioned intake and allocation request together. Verify the source checksum and use only records explicitly requested for allocation with confirmed classification. Keep candidates, working files, and historical revisions under their existing intake references. Reconcile aliases against the manufacturing product code, retail SKU or slug, and variant SKU. Supply `existing_product_id` explicitly when the match is confirmed. New products use an existing workspace category via `legacy_category_id`.

An authorized administrator calls `POST /api/mfg/registry/allocations` with `contract: "R001"`, `intake_id`, `name`, `classification` and `legacy_aliases`. Classification requires the registered category and product type. Optional attributes include fit, age, sleeve construction and length, hem, neckline, application, collection, brand and lifecycle. Optional intake evidence includes `manifest_revision`, `manifest_sha256`, and `assessment_path`. `family_key` records Claude's grouping. `work_state` is `queued` or `active`. `priority` and `unresolved_issues` are optional.

A retry of the same request returns the original mapping and timestamp. A changed request for the same intake, retired identity, alias collision, or unregistered classification returns 409. Reconcile conflicts before retrying. Export mappings through `GET /api/mfg/registry/allocations` (JSON, optional exact `q` for code or alias) or `GET /api/mfg/registry/allocations.csv`. Include the environment when handing off exports. A disposable allocation cannot authorize file migration using a production ID.

## 03 Registration, 04 Import Results, and 05 Development Status

Upload each supported file through the existing private manufacturing Files endpoint. Use the supported file category for its format. CSV and JSON evidence use the Registry evidence category. Record the returned UUID for the exact file version and compare SHA-256 with the source. The original filename remains attached to the file version.

Administrators submit `PUT /api/mfg/registry/allocations/{id}/manifests/{kind}`. Use `registration` or `development` for `kind`, `contract: "R001"`, an increasing integer `sequence` per kind, and the current `product_revision` number. Each optional `files` entry supplies `version_id`, a Forge file `role`, and optionally `sha256`. Supply `folder_id` as a Dropbox `id:…` where available, and `source_reference` to cite the manifest. Optional fields are `work_state`, `priority`, `blocker`, and `note`. Development builds such as D001 and D002 belong in source references or evidence notes.

Repeat the same sequence with identical content to verify the receipt. Changed sequence content, a stale new sequence, a stale product revision, a checksum mismatch, or a file change on an approved revision returns 409. Missing file versions return 404. Forge rolls back incomplete manifest and association writes. The separate file upload remains in the private file library under the normal Files workflow. Manifest history and pinned file versions are visible in the staff product workspace under Registration. Status imports record evidence without changing verified checklist completion. Staff verify applicable requirements through the existing checklist.

Size charts, assessments, and build manifests may be registered while the garment is in development. Preserve legacy folder references and original files until the confirmed ID mapping and migration plan are approved. Forge does not automatically move Dropbox folders or publish retail listings.

## Term and filename APIs

Product staff can read `GET /api/mfg/registry/terms`. An administrator with recorded authority can append a code through `POST /api/mfg/registry/terms` using its dimension, code, label and approval source. Create product-scoped colorways through `POST /api/mfg/registry/allocations/{id}/colorways` with a label, approved color codes by region and approval source. SKU generation accepts governed fit and size codes, a registered product colorway, and an optional stocked configuration suffix. C000 is unavailable for stocked SKUs. Generate a filename at `POST /api/mfg/registry/allocations/{id}/filename` with the registered `file_version_id`, `size` (or `ALL`), approved `asset_type`, hyphenated `description`, and `extension`. The returned name uses the stored asset version. Generating a name does not rename a file.

## Release and rollback

Apply Alembic `f092686dfd75` after the corrective release migrations. Back up and rehearse against a protected restored copy. Verify the migrated IDs and associations before authorized intake. No product IDs are allocated by the migration. On a pre-use database the downgrade removes the additive registry schema and evidence category. Once operational data exists, roll back the application while retaining the registry tables and allocations. Preserve the allocation log and counters in backups and disaster recovery so identifiers cannot be reused. Keep direct writes to allocation tables limited to the application and database operators.

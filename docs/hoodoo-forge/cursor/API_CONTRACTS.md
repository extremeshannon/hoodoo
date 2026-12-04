# Forge API notes

Updated 2026-12-04. Schema remains `forge.monitor.v1`.

Working bases, same deployment:

- `https://www.hoodooak.com/api/v1/forge`
- `https://forge.hoodooak.com/api/v1/forge`

Unauthenticated GET and POST on that base return 401. Ingest still requires `Authorization: Bearer hfm_...`. The example value is `hfm_REPLACE_ME`.

`GET /api/v1/forge/home` requires manufacturing view and returns `forge.home.v1`. Counts are stored rows. Scheduling and unimplemented modules are `not_available`. Stated equipment facts are notes, not costs.

`GET /api/v1/forge/monitor` is the live dashboard. A progress sentence stays text. Screenshot URLs require a staff reader.

No command submission route exists.

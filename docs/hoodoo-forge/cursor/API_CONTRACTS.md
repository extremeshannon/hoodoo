# Forge API notes

Updated 2026-12-04. Schema remains `forge.monitor.v1`.

Working bases, same deployment:

- `https://www.hoodooak.com/api/v1/forge`
- `https://forge.hoodooak.com/api/v1/forge`

Unauthenticated GET and POST on that base return 401. Ingest still requires `Authorization: Bearer hfm_...`. The example value is `hfm_REPLACE_ME`.

`GET /api/v1/forge/home` requires manufacturing view and returns `forge.home.v1`. Counts are stored rows. Scheduling and unimplemented modules are `not_available`. Stated equipment facts are notes, not costs.

`GET /api/v1/forge/vault`, `GET /api/v1/forge/materials`, and `GET /api/v1/forge/equipment` require the same manufacturing view. They read existing product, file, material, and equipment rows. Missing cost, stock, model, and heat-transfer values are null. These routes do not create rows.

`GET /api/v1/forge/config`, `/fit`, `/flow`, `/approve`, `/cost`, and `/qc` require the same manufacturing view. They return stored configurator options, measurements, orders, revisions, BOM and cost snapshots, and inspections. A null money field is the words `not configured` in the text, never `0`. `GET /api/v1/forge/stitch` returns `state: not_available`. These routes do not create rows, approve revisions, or start a connector.

`GET /api/v1/forge/monitor` is the live dashboard. A progress sentence stays text. Screenshot URLs require a staff reader.

`GET /api/v1/forge/connect` requires manufacturing view and returns `forge.connect.v1` with `state` `not_available`. The jobs list is empty. Planned connector names are labeled not operational. This route does not submit a job.

`GET /api/v1/forge/patterns` requires manufacturing view and returns stored pattern code, name, type, status, and stored size names. It does not approve patterns or add sizes.

`GET /api/v1/forge/suppliers` requires manufacturing view. It returns stored supplier code and name. A missing email or phone is the words `not recorded`. The route does not return the address itself.

`GET /api/v1/forge/requirements` requires manufacturing view. It returns stored status counts and blocked rows. Statuses with no rows are omitted. No completion percentage is calculated.

No command submission route exists. No connector job route exists.

## Draft connector jobs (`forge.connect.jobs.draft.v0`)

This section is a draft for Claude. It is not implemented. Do not send jobs. No connector is operational: CLO3D, Illustrator, Photoshop, InDesign, Wasatch, LightBurn, vision, nesting, or Wilcom / Forge Stitch. No credential is included. The example token remains `hfm_REPLACE_ME`.

Claude should accept or revise this envelope before any table or write route is added. Connector-specific `job_type` strings stay TBD, including the provisional Wilcom names in `FORGE_STITCH.md`.

Proposed later base, same hosts as today: `/api/v1/forge/jobs`. Auth would reuse the existing bearer credential. Staff session cookies would not submit jobs.

Proposed states, none of which are stored today: `queued`, `acknowledged`, `running`, `cancelled`, `failed`, `completed`.

- **Submit** `POST /api/v1/forge/jobs`. Body: `contract_version` (`forge.connect.jobs.draft.v0`), `connector` (one of the names above), `job_type` (string Claude defines), `idempotency_key`, and `inputs` as references to existing file ids. Do not embed tokens or file bytes.
- **Retrieve** `GET /api/v1/forge/jobs/{id}`. Returns the stored job, its state, and the last error if one was posted.
- **Ack** `POST /api/v1/forge/jobs/{id}/ack`. The connector says it accepted the job. This is not progress and not a result.
- **Progress** `POST /api/v1/forge/jobs/{id}/progress`. Body is a short text message and an optional timestamp. Do not send an invented percent complete.
- **Cancel** `POST /api/v1/forge/jobs/{id}/cancel`. Allowed only from `queued` or `acknowledged` until Claude says otherwise. A cancel is a request, not proof the desktop application stopped.
- **Error** object, used by ack, progress, and results: `{"code": "string", "message": "string"}`. No stack traces and no local paths that contain a user profile.
- **File transfer**. Inputs and results refer to existing manufacturing file ids. A second file store is out of scope. Byte upload limits stay TBD with Claude and must not reuse the screenshot route by accident.
- **Results** `POST /api/v1/forge/jobs/{id}/result`. Body: `state` `completed` or `failed`, optional `outputs` as existing file ids, and optional `error`. A result does not approve a pattern, change a price, or mark a connector operational.

Until Claude accepts this draft, the only live Connect route is the staff read above.

## Rate limits and request spacing

Verified from `backend/app/forge/service.py`, `backend/app/forge/router.py`, `backend/app/forge/errors.py`, and `/etc/nginx/sites-available/hoodooak.com` (2026-12-04).

- **Limiter scope and buckets**: In-process monotonic cooldown map keyed by `(agent_id, kind)` (guarded by `threading.Lock()`, single-worker `uvicorn`, resets on container restart; nginx adds no `limit_req`). Endpoints do **not** share one per-agent bucket.
- **Per-`(agent_id, kind)` minimum intervals**:
  - `POST /api/v1/forge/agents/heartbeat` (`heartbeat`): **3 s**
  - `POST /api/v1/forge/status` (`status`): **10 s**
  - `POST /api/v1/forge/screenshots` (`screenshot`): **2 s**
  - `POST /api/v1/forge/events` (`events`): **1 s**
  - `POST /api/v1/forge/tests` (`test`), `POST /api/v1/forge/milestones` (`milestone`), `POST /api/v1/forge/owner-actions` (`action`), `POST /api/v1/forge/alerts` (`alert`): **1 s** each (separate per-kind buckets via `_INTERVALS.get(kind, 1)`)
  - `GET /api/v1/forge/commands` and staff endpoints: no Forge rate limit.
- **Six-second spacing and burst behavior**:
  - A 6-second global gap between requests is **not** a server rule; it is the Windows agent's client-side pacing choice (`0.1.4+`).
  - Within the same `(agent_id, kind)` bucket, burst allowance is **0** (`burst = 1`): a second non-duplicate write within that bucket's cooldown returns `429`.
  - Across different buckets, bursts are allowed immediately (e.g., `heartbeat`, `status`, `events`, and one `screenshot` in the same cycle all succeed back-to-back).
  - Note: 6 s global pacing does **not** protect `POST /status` (`10 s` cooldown) if two new status revisions arrive within 10 s (for example, immediately across an agent restart); two screenshots in one cycle only need **2 s** between them.
- **429 response shape and retry**:
  - HTTP `429` with header `Retry-After: <int>` (`max(1, ceil(remaining))` seconds) and JSON body:
    `{"error": {"code": "rate_limited", "message": "This report arrived faster than the accepted interval.", "retry_after_s": <int>}}`
  - Honor `Retry-After` / `retry_after_s` on `429`, and retry `429`/`5xx` with backoff.
- **Upload size, type, and timestamp limits**:
  - JSON bodies (`/agents/heartbeat`, `/status`): canonical sorted UTF-8 JSON `<= 1,000,000` bytes (`400 document_too_large`).
  - Event batches (`/events`, `/tests`, `/milestones`, `/owner-actions`, `/alerts`): non-empty `events` list (`400 invalid_events`); event `id` matches `^[A-Za-z0-9][A-Za-z0-9_-]{7,79}$` (`400 invalid_event_id`); `message` trimmed/capped at 500 chars (`type` 40, `source` 80, `session_id` 80); canonical stored JSON `<= 1,000,000` bytes.
  - Screenshots (`POST /screenshots`): `<= 8 MiB` (`8,388,608` bytes, `400 image_too_large`); magic-byte verified JPEG, PNG, or WebP (`400 unsupported_image`; client filename ignored); `kind` in `{"screenshot", "3d", "2d", "artwork"}` (`400 invalid_kind`); lowercase 64-hex `sha256` matching uploaded bytes (`400 invalid_sha256` / `sha256_mismatch`). Nginx `client_max_body_size` is `2048m`.
  - Timestamp freshness: `heartbeat` (`ts_utc` or `generated_at_utc`) and `status` (`generated_at_utc`) within past **15 minutes** and future **2 minutes**; `events` (`ts_utc`) and `screenshots` (`captured_at_utc`) within past **7 days** and future **2 minutes** (`400 stale_timestamp`).
- **Idempotency and replay behavior**:
  - Rate-limit slots are reserved **only** for new non-duplicate documents/screenshots or event batches with `created > 0`.
  - `heartbeat` / `status` are keyed by `(agent_pk, kind, revision)` (`instance-counter` with strictly increasing integer `counter` per `instance`; `/status` optional `Idempotency-Key` header must match `revision`, else `400 idempotency_mismatch`). Exact replay (`revision` + matching canonical `body_sha256`) returns `200 {"accepted": true, "duplicate": true, "revision": "..."}` without hitting rate limits; reused `revision` with changed body returns `409 revision_conflict`; non-increasing counter for the same `instance` returns `409 revision_not_increasing`.
  - Events are keyed by `(agent_pk, id)`. Activity, tests, milestones, and owner actions use a canonical `body_sha256` over `{id, ts_utc, type, source, message, session_id}`. An identical replay increments `duplicates` and does not consume the rate limit when `created == 0`. A different message on the same `id` returns `409 event_conflict`.
  - Alerts have one stored row per `(agent_pk, id)`. `status.notifications` and `POST /alerts` both write that row. A later post with the same id and the same message is a duplicate, including when `source`, `session_id`, or severity differ. A different message is still `409 event_conflict`. Dashboard totals normalize `critical`/`error`/`fatal`/`severe`/`high` to critical, `warning`/`warn`/`medium` to warning, and every other reported severity, including `normal`, to info, so the three counts add up to the item count.
  - `GET /api/v1/forge/monitor` keeps `forge-agent-51982cd23578` as the primary card when that agent is active. Other agents appear under `workstations` and do not replace the primary card. `current_task.state` is `current`, `last_known`, `idle`, or `unknown`, with `at` set from `development.task_started`, else `development.updated`, else the status time.
  - Screenshots are keyed by `(agent_pk, sha256)`. Exact `sha256` replay returns `200 {"accepted": true, "duplicate": true, "id": "<uuid>"}` without rewriting disk or consuming the screenshot cooldown.

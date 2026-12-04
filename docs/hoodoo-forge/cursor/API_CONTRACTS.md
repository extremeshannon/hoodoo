# Forge Monitor API contract

Schema: `forge.monitor.v1`. Base path: `/api/v1/forge`. This is the contract Claude's uploader should call. No production credential is included.

## Authentication

Agent routes require `Authorization: Bearer hfm_...`. The token is created by `POST /agents` with a manufacturing admin:

```json
{"agent_id": "win-dev-01", "name": "Development computer"}
```

The response includes `token` once. `GET /agents` lists prefix, name, and revocation state, never the token. `POST /agents/{agent_id}/revoke` disables it. Creating the same `agent_id` again after revocation rotates the token. Creating it while one is active returns 409.

Staff routes accept the site session cookie or a staff bearer token. `mfg.view` reads. `mfg.admin` issues tokens and resolves owner actions. Anyone else gets 401 when signed out and 404 when signed in without the grant.

## Agent writes

`POST /agents/heartbeat` stores `HEARTBEAT.json`.

`POST /status` stores `LIVE_STATUS.json`. Optional header `Idempotency-Key` must equal `revision`.

`POST /events`, `POST /tests`, `POST /milestones`, `POST /owner-actions`, and `POST /alerts` take:

```json
{"schema_version": "forge.monitor.v1", "agent_id": "win-dev-01", "events": [{"id": "8c1a0e2b4d6f4890", "ts_utc": "2026-12-04T07:40:00Z", "type": "activity", "source": "claude", "message": "Pattern created", "session_id": "sess-1"}]}
```

`POST /screenshots` is multipart: file field `image`, fields `kind` (`screenshot`, `3d`, `2d`, `artwork`), `app`, `captured_at_utc`, `source`, `sha256`.

`GET /commands` returns:

```json
{"pull_enabled": false, "commands": [], "agent_id": "win-dev-01"}
```

There is no command submission route.

## Rules

- Revision format is `instance-counter`. It must increase per instance.
- Same revision or event id with the same body: 200, `duplicate: true`.
- Same revision or event id with a different body: 409, code `revision_conflict` or `event_conflict`.
- Heartbeat and status older than 15 minutes, or more than 2 minutes in the future: 400, code `stale_timestamp`.
- Events and screenshots older than 7 days: 400.
- `agent_id` mismatch: 403, code `agent_mismatch`.
- Too fast: 429, code `rate_limited`, with `retry_after_s`. Heartbeat interval 3 seconds. Status interval 10 seconds.
- Image must be JPEG, PNG, or WebP by magic bytes, at most 8 MB, and the sha256 must match.
- Error body: `{"error": {"code": "stale_timestamp", "message": "...", "retry_after_s": 3}}`.

## Staff reads

`GET /monitor` returns `forge.monitor.dashboard.v1`.

Counts are `null` with state `not_reported` when the agent did not send them. A present number, including zero, is state `reported`. `progress` is a number only when the agent sent a number. A string progress value is returned as `progress_text` and the numeric `progress` is null.

`POST /owner-actions/{id}/resolve` records a staff resolution. It does not delete the event.

`GET /notifications/preferences` and `POST /notifications/preferences` with `{"in_app": true}` save an in-app preference. The response always includes `"push_available": false`.

`GET /screenshots/{id}` returns the image to a staff reader. `Cache-Control` is `no-store`.

## Local check

```
docker run --rm --network host \
  -v /home/ubuntu/projects/hoodoo-p17:/repo -w /repo/backend \
  -e PYTHONPATH=/repo/backend -e REPO_ROOT=/repo \
  hoodoo-api:latest \
  sh -c 'pip install --quiet pytest httpx && python -m pytest -q tests/test_forge_monitor.py --tb=short'
```

9 passed on 2026-12-03 against `127.0.0.1:5437`. Do not point this command at the production database.

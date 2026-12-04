# Cursor test results

Date: 2026-12-03. Environment: disposable Postgres `hoodoo_phase_testdb` on `127.0.0.1:5437`. Production `hoodoo_db` on `127.0.0.1:5435` was not contacted.

Command:

```
docker run --rm --network host \
  -v /home/ubuntu/projects/hoodoo-p17:/repo -w /repo/backend \
  -e PYTHONPATH=/repo/backend -e REPO_ROOT=/repo \
  hoodoo-api:latest \
  sh -c 'pip install --quiet pytest httpx && python -m pytest -q tests/test_forge_monitor.py --tb=short'
```

Result: 9 passed.

Covered:

- Signed-out `/forge/monitor`, `/manufacturing/monitor`, and `/manufacturing` redirect to login.
- A staff manufacturing reader can open the page. A customer and a staff user without a manufacturing grant receive 404 on the API.
- An empty dashboard reports "not reported" for tests, alerts, and owner actions. Those counts are null, not zero.
- A reported test block of zeros stays zero. A live-shaped snapshot with passed 11 and failed 0 is shown as reported, and `running` stays null because it was absent.
- A progress sentence is kept as text. No percent bar is invented from it.
- Heartbeat and status replays of the same revision return the original document. A changed body for the same revision returns 409. A timestamp older than 15 minutes returns 400.
- Event ids are idempotent. The same id with a different message returns 409.
- Screenshots must match sha256 and JPEG, PNG, or WebP magic bytes. The client filename is ignored. Files over the limit are rejected.
- A reader cannot resolve an owner action. A manufacturing admin can. Resolving does not rewrite the agent document.
- `GET /api/v1/forge/commands` returns `pull_enabled: false` and no commands. `POST /api/v1/forge/commands` is 405.
- A revoked agent credential returns 401. Push availability stays false.
- The public homepage still says Hoodoo Alaska and does not say Hoodoo Forge.

Not verified: an iPhone install, a live post from the Windows agent, or a production deploy. The Windows Dropbox folder is not mounted on the VPS, so these tests did not read `Live Monitor`.

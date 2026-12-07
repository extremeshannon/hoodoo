# Assignment lifecycle (Phase 5)

Machine vocabulary for `forge_command_assignments.lifecycle_state`. Distinct from bridge `stage` strings in Dropbox queue files.

## States

`DRAFT`, `QUEUED`, `AUTHORIZED`, `DISPATCHED`, `ACKNOWLEDGED`, `RUNNING`, `BLOCKED`, `PAUSED`, `AWAITING_REVIEW`, `REVISION_REQUIRED`, `ACCEPTED`, `COMPLETED`, `FAILED`, `CANCELLED`.

## API

- `GET /api/v1/forge/command/queue` — bucketed queue (`forge.development_queue.v1`).
- `POST /api/v1/forge/command/assignments/{key}/lifecycle` — owner transition (`mfg.admin`). Body: `{"lifecycle_state":"AUTHORIZED","note":""}`.

## Queue categories

`website`, `command_center`, `manufacturing`, `product`, `clo3d`, `illustrator`, `photoshop`, `indesign`, `laser`, `dyesub`, `infrastructure`, `testing`, `documentation`, `quality_control`.

## Operational mode

While mode is `STANDBY`, execution readiness is **blocked** for assignment dispatch regardless of lifecycle state. Lifecycle metadata may still advance for planning and review.
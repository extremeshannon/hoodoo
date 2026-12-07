# Phase 5 feature acceptance matrix

**Deployed API baseline:** `9e2afcc` + migrations through `e3c7a9b12f40`. **Mode:** STANDBY unless E2E test.

| Feature | Implemented | Verified | Notes |
|---------|-------------|----------|-------|
| Central development queue | Yes | API `GET /command/queue` | Buckets from `lifecycle_state` |
| Assignment lifecycle | Yes | Unit + admin API | Bridge `stage` map older vocabulary |
| Assignment dependencies | Yes (bridge) | Existing tests | `depends_on` in Inbox schema |
| Resource conflict prevention | Partial | STANDBY blocks dispatch | No multi-workstation file lock yet |
| Review / revision | Partial | Lifecycle states + bridge | ChatGPT review file schema documented |
| Authorization enforcement | Yes | Tests + STANDBY gate | Grants unchanged |
| Agent capability reporting | Yes | Infrastructure payload | Per-computer `capabilities` |
| Workstation app status | Yes | NORTH scoped | BASE Claude scoped |
| AI budget | Yes | API read/write | No connector auto-import |
| Mobile Command Center | Yes | UI deployed | Sticky ack / check-now |
| Scheduled supervision | Yes | Metadata API | Inactive in STANDBY |
| Claude coordination | Yes | Readiness layers | Checkpoint inbox API |
| Large checkpoints | Yes | API issue/complete | Dropbox Desktop path |
| Backup automation | Yes | MfgBackupRun + deploy upload | Daily schedule = existing timer |
| Storage monitoring | Yes | Phase 4 deploy | Snapshot collector |
| Manufacturing sync fix | Yes | Tests | **Prod sync run required** |

Legend: **Verified** = automated test or production probe with evidence in Phase 5 reports.
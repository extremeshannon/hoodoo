# Claude coordination readiness — verified framework

**Date:** 2026-12-07 UTC  
**Operational mode:** STANDBY (unchanged)

## Separate readiness layers

Infrastructure payload (`readiness_layers`, schema `forge.readiness_layers.v1`) reports four **independent** layers per computer:

| Layer | Meaning |
| --- | --- |
| `computer_connectivity` | Forge Monitor heartbeat / connectivity |
| `agent_availability` | ChatGPT/Cursor/Claude presence for that workstation |
| `connector_availability` | Manufacturing apps and connectors **on that computer only** |
| `assignment_execution_readiness` | Operational mode + agent/blocker gating |

## BASE vs NORTH reconciliation

- Claude `PROGRESS_LATEST.json` (via `claude_progress_report`) is applied only when `computer == HOODOO-BASE`.
- **HOODOO-NORTH** connector layer explicitly states connectors are local to NORTH and **never inherited** from BASE Claude progress.
- Capability cards for NORTH creative apps use `source: workstation_scope` with the same rule.

## Large checkpoints (no 25 MB Claude upload)

1. Owner or API issues inbox folder: `POST /api/v1/forge/command/checkpoints/issue`.
2. HOODOO-BASE copies files via **Dropbox Desktop** into `/Hoodoo Forge/Development Status/Claude/Checkpoints/Inbox/{checkpoint_id}/`.
3. Complete: `POST /api/v1/forge/command/checkpoints/{checkpoint_id}/complete` with file manifest.

## Execution while CLO3D active

STANDBY blocks new assignment dispatch. Claude progress may report CLO3D activity on BASE without Forge Command dispatching interrupting work.

## Evidence

Production four-computer monitoring acceptance: `COMPUTER_MONITORING_REPORT.md`. Infrastructure export: `INFRASTRUCTURE_STATUS_VERIFIED.json`.
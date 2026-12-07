# Authorized development assignments from ChatGPT

Same pipeline as the read-only Inbox: ChatGPT commits an envelope to `inbox/` in the private repo
`extremeshannon/hoodoo-forge-command` (or drops it in the Dropbox Inbox). Nothing new is created. A
development assignment is `operation: "assignment"` with a required `scope`; see
`EXAMPLE_DEVELOPMENT_ASSIGNMENT.json` and `ASSIGNMENT_SCHEMA.json`.

## Authorization (all must hold)

1. Shannon started a development session (Start development) and issued the **development grant**
   on the Forge Command page (separate from the read-only grant; default scope `scratch`, recipient `cursor`,
   1 hour, 1 open assignment; max 4 hours, 3 open). It expires on its own and can be revoked at any time.
2. Sender is `chatgpt`; scope kind matches the recipient (`scratch` -> cursor, `workstream` -> claude) and is inside the grant.
3. `completion_criteria` present; scratch paths are inside `.forge-scratch/<assignment id>/`.
4. Capabilities are limited to `read_repository`, `write_scratch_file`, `write_forge_command_result`.
5. Text does not name protected resources (production paths, secrets/tokens, database) or actions a development
   grant never covers. These checks are a tripwire only; the real boundaries are the grant, the per-assignment
   scratch folder, filesystem permissions for the `forge-cursor` user, and a no-shell tool profile.

A development grant never authorizes production deployment, computer restarts, application termination,
destructive operations or manufacturing release. They have no grant at all.

Outcomes: **hold** (no/expired/revoked grant, session not running, open limit; the file stays and is retried),
**reject** (an Errors file is written and the id is spent), **allow** (registered, queued).
Duplicate ids are acknowledged once and never run twice; a different body under a used id is ignored.

## Lifecycle and returns

`queued -> accepted -> running -> completed | failed` (or `blocked`). Cursor's result is judged by the host
runner, not the model: no tracked file changed, nothing written outside the scratch folder, at least one
deliverable exists. Otherwise the run is marked failed (`scope_violation` or `no_deliverable_created`).

ChatGPT reads, all machine-readable and secret-free:

- `Status/forge-command-status.json` (`forge.command.status.v2`): infrastructure, `agent_availability`,
  `assignments.current/completed` (each with `lifecycle`, `scope`, `report`, `deliverables`), `blockers`,
  `required_owner_decisions`, `session.development_grant`, `audit.recent`.
- `Reports/{id}.json` (`forge.command.completion.v1`): summary, state, deliverable hashes, evidence, blockers, owner decisions.
- `Deliverables/{id}/` small text deliverables; `Acknowledged/{id}-ack.json`; `Results/{id}.json`.
- Audit history: `command-audit.jsonl` (`forge.command.audit.v1`, metadata only) and `GET /api/v1/forge/command/audit`.

The bridge has no GitHub write credential, so returns go through Dropbox as before.

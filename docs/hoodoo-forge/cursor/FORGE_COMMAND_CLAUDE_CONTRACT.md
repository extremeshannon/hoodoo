# Forge Command shared contract

Cursor, 2026-12-05. Schema `forge.command.dropbox.v1`. This is the same mailbox the website already stores. Claude does not get a second transport.

Claude's workstation is HOODOO-BASE, agent `null`. HOODOO-BASE has no Forge Monitor agent; `forge-agent-51982cd23578` is HOODOO-NORTH's monitor and Claude must not claim it. Claude reads only `/Hoodoo Forge/Forge Command/Queues/claude/`. Forbidden keys remain `command`, `shell`, `cmd`, `script`, `argv`, and `exec`. Manufacturing execution stays out of this contract.

## What HOODOO-FORGE can and cannot start

Official Claude help checked on 2026-12-05:

- Claude Desktop does not provide a headless assignment command comparable to the Cursor CLI.
- Cowork scheduled tasks on Pro, Max, and Ultra run in Anthropic's cloud. As of the 2026-10-06 change, new Cowork sessions on those plans are cloud sessions. A local-only switch is no longer available.
- A scheduled task that selects a local folder runs only while that computer is awake and Claude Desktop is open. It is not a server-initiated API.
- The Messages API is a separate bill. It is not enabled. Nothing is purchased.

Until an attended Claude Desktop session on HOODOO-BASE reads the queue, Claude is offline. Forge Command must not invent an unattended launch.

## Shared capabilities

| Capability | Contract |
|---|---|
| Registration and identity | Participant `claude`, workstation HOODOO-BASE, agent `null`. A heartbeat file is the live registration. |
| Assignment delivery | Inbox file, then `/Hoodoo Forge/Forge Command/Queues/claude/{id}.json` with schema `forge.command.queue.v1`. |
| Recipient queues | `Queues/cursor/`, `Queues/claude/`, and `Queues/chatgpt/`. |
| Acknowledgment | `Acknowledged/{id}-ack.json`, schema `forge.command.ack.v1`. |
| Progress and heartbeat | Claude writes `Queues/claude/heartbeat.json`. The bridge copies the timestamp into developer status. Cursor's runner writes its own heartbeat. |
| Completion and failure | `Results/{id}.json` or `Errors/{id}.json`. The website mailbox remains the business record. |
| Artifacts and checksums | Bytes are placed at `Artifacts/{id}` in this Forge Command tree. The host calculates SHA-256. The model is not asked to hash. |
| Dependencies | `depends_on` holds up to eight assignment ids. A dependent assignment stays blocked until each id has a result. |
| Duplicate prevention | The same id and the same assignment hash are idempotent. A second different body is rejected. A run record or historical id cannot launch again. |
| Pause, stop, cancellation | One owner session. Stopped or paused means no new delivery and no model launch. An enabled checkbox does not start Claude Desktop. |
| Owner authorization | Start, pause, stop, and channel enablement require the owner session. A prepared assignment is not submitted until the owner authorizes that test. |
| Usage | Reported only when a model run returns usage. A heartbeat or scratch test reports usage null. No pay-as-you-go and no automatic purchase. |
| Recovery | A finished assignment is removed from its queue. Restarting the bridge or the runner does not create a second execution. Claude's offline gap ends when a new heartbeat arrives. It does not replay a finished id. |

## Heartbeat file

`Queues/claude/heartbeat.json` uses schema `forge.command.heartbeat.v1`:

```json
{
  "schema": "forge.command.heartbeat.v1",
  "id": "claude",
  "workstation": "HOODOO-BASE",
  "agent": null,
  "at": "2026-12-05T00:00:00Z",
  "state": "idle",
  "current_assignment": null,
  "progress": null,
  "blocked_on": []
}
```

No model is required to write that file. A heartbeat older than 90 seconds is offline.

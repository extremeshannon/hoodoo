# Windows telemetry install (HOODOO-NORTH and HOODOO-BASE)

Each computer has its own identity and its own token. No token is shared and none is stored in this repository.

| Computer | Agent id | Notes |
| --- | --- | --- |
| HOODOO-NORTH | `forge-agent-hoodoo-north-telemetry` | Added beside the existing Forge Monitor registration `forge-agent-51982cd23578`, which is untouched and keeps its history. The dashboard merges both under HOODOO-NORTH. |
| HOODOO-BASE | `forge-agent-hoodoo-base` | New, independent registration (Claude's workstation). |

## Owner steps (about two minutes per computer)

1. In the Forge dashboard, Agents page: register `forge-agent-hoodoo-north-telemetry` (name `HOODOO-NORTH telemetry`) and `forge-agent-hoodoo-base` (name `HOODOO-BASE`). Each token is shown once; copy it.
2. On the computer, copy the `tools\forge-host-telemetry` folder (it contains `forge_host_telemetry.py` and `windows\`).
3. Open PowerShell **as Administrator** and run (on HOODOO-NORTH):

```powershell
cd <path>\tools\forge-host-telemetry\windows
powershell -ExecutionPolicy Bypass -File .\Install-ForgeTelemetry.ps1 -Computer HOODOO-NORTH
```

   On HOODOO-BASE:

```powershell
cd <path>\tools\forge-host-telemetry\windows
powershell -ExecutionPolicy Bypass -File .\Install-ForgeTelemetry.ps1 -Computer HOODOO-BASE
```

   Paste the token at the hidden prompt. Add `-Python "C:\Path\python.exe"` if Python is not on PATH. The script refuses to run on the wrong computer.

## Where things go

- Collector: `C:\ProgramData\Forge\telemetry\forge_host_telemetry.py`
- Token: `C:\ProgramData\Forge\hoodoo-north.token` or `hoodoo-base.token` (SYSTEM and Administrators, read only)
- State: `C:\ProgramData\Forge\<computer>.state.json`
- Task: Task Scheduler, `Forge Host Telemetry` (at boot, SYSTEM, limited rights, restarts itself)

## Safety

The installer does not restart the computer and does not stop, start or change Claude, Cursor, CLO3D, the Forge Monitor or any other task. It first runs the collector with `--dry-run` (nothing is sent). The collector has no listening port, no remote commands and sends only the documented `telemetry` block; unreadable metrics are omitted, not sent as zero.

## Verify

```powershell
Get-ScheduledTask 'Forge Host Telemetry' | Get-ScheduledTaskInfo
```

Then open Infrastructure in the dashboard: the computer shows hardware telemetry within about a minute. Until then it shows "not reported", never zero.

## Remove

```powershell
.\Uninstall-ForgeTelemetry.ps1 -RemoveFiles
```

## Compatibility

Collector and server speak the existing `forge.monitor.v1` heartbeat with the `forge.host.telemetry.v1` block, validated by the same endpoint the Forge Monitor uses. Verified by `tests/test_forge_infrastructure.py::test_north_keeps_its_monitor_registration_and_adds_a_separate_telemetry_identity`. Live visual acceptance on the two Windows computers is still pending the owner's install.

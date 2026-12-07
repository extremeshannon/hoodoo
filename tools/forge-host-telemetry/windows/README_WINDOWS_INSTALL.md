# Windows telemetry install (HOODOO-NORTH and HOODOO-BASE)

Package version 1.1.0 (collector 1.1.0). See `MANIFEST.json` for file hashes. 1.1.0: each hardware metric is read on its own; one that cannot be read is named in the report as unavailable and never stops the others or the install.

Each computer has its own identity and its own token. No token is shared and none is stored in this repository.

| Computer | Agent id | Notes |
| --- | --- | --- |
| HOODOO-NORTH | `forge-agent-hoodoo-north-telemetry` | Added beside the existing Forge Monitor registration `forge-agent-51982cd23578`, which is untouched and keeps its history. The dashboard merges both under HOODOO-NORTH. |
| HOODOO-BASE | `forge-agent-hoodoo-base` | New, independent registration (Claude's workstation). |

## Owner steps (about two minutes per computer)

1. In the Forge dashboard, Agents page: register `forge-agent-hoodoo-north-telemetry` (name `HOODOO-NORTH telemetry`) and `forge-agent-hoodoo-base` (name `HOODOO-BASE`). Each token is shown once; copy it.
2. On the computer, copy the Dropbox folder `/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/` (Dropbox sync does this if the folder is synced). It already contains `forge_host_telemetry.py`; there are no other dependencies beyond Python 3.9+ (the existing Forge Monitor already uses Python).
3. Easiest: right-click `Install Forge Telemetry - HOODOO-NORTH.cmd` (or `-BASE`) and choose Run as administrator, paste the token, done. Or open PowerShell **as Administrator** and run (on HOODOO-NORTH):

```powershell
cd "<Dropbox>\Hoodoo Forge\Modules\Forge Monitor\windows-telemetry"
powershell -ExecutionPolicy Bypass -File .\Install-ForgeTelemetry.ps1 -Computer HOODOO-NORTH
```

   On HOODOO-BASE:

```powershell
cd "<Dropbox>\Hoodoo Forge\Modules\Forge Monitor\windows-telemetry"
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

Dropbox location: `/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/`. Files are listed with SHA-256 in `MANIFEST.json`.

Collector and server speak the existing `forge.monitor.v1` heartbeat with the `forge.host.telemetry.v1` block, validated by the same endpoint the Forge Monitor uses. Verified by `tests/test_forge_infrastructure.py::test_north_keeps_its_monitor_registration_and_adds_a_separate_telemetry_identity`. Live visual acceptance on the two Windows computers is still pending the owner's install.

## Credential configuration

- Tokens are created only on the Forge Agents page by the owner, shown once, and start with `hfm_`. They are never stored in Dropbox, GitHub or this package.
- The installer stores the token you paste in `C:\ProgramData\Forge\hoodoo-north.token` / `hoodoo-base.token`, locked to SYSTEM and Administrators. To supply a file instead: save the token alone in a text file and add `-TokenFile "C:\path\token.txt"`; delete that file afterwards.
- To rotate or revoke: revoke the agent on the Agents page, issue a new token, delete the `.token` file and re-run the installer.
- HOODOO-NORTH's existing Forge Monitor credential is not used or changed.

## If something is unavailable or the check fails

The installer saves the full output, including any Python traceback, to `C:\ProgramData\Forge\telemetry-diagnostic-<computer>.txt`. Unreadable metrics are listed as a warning and the install continues; the dashboard shows that metric as "Not reported" with the reason. Only a collector that cannot build a report at all stops the install, and the message names the diagnostic file.

To collect diagnostics by hand (sends nothing):

```powershell
python "C:\ProgramData\Forge\telemetry\forge_host_telemetry.py" --agent-id forge-agent-hoodoo-base --computer HOODOO-BASE --diagnose
```

Re-running the installer keeps an existing valid credential (`hoodoo-base.token`) and replaces only the collector files and its own scheduled task.

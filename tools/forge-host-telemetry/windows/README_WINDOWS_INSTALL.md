# Windows telemetry install (HOODOO-NORTH, HOODOO-BASE, HOODOO-LAPTOP)

Package version **1.1.2** (collector 1.1.0). See `MANIFEST.json` for file hashes.

Each computer has its own identity and its own token. No token is shared and **none is stored in this repository or in Dropbox**.

| Computer | Agent id | Notes |
| --- | --- | --- |
| HOODOO-NORTH | `forge-agent-hoodoo-north-telemetry` | Beside the existing Forge Monitor registration `forge-agent-51982cd23578` (untouched). Dashboard merges both under HOODOO-NORTH. |
| HOODOO-BASE | `forge-agent-hoodoo-base` | Claude / CLO3D / Adobe manufacturing workstation. |
| HOODOO-LAPTOP | `forge-agent-hoodoo-laptop` | Owner laptop — Cursor Desktop development. |

## Windows computer name (required)

The installer checks `$env:COMPUTERNAME` against the chosen computer name. The PC must be named exactly **HOODOO-LAPTOP**, **HOODOO-BASE**, or **HOODOO-NORTH** before install. Rename in Windows Settings if needed (no restart required for the rename itself to take effect on next logon; the installer does not restart the PC).

## Owner steps (about two minutes per computer)

1. **Credential:** Forge Command → [Computers](https://forge.hoodooak.com/forge/command/computers) → select the computer → **Install** or **Rotate credential**. Copy the one-time token (`hfm_…`). It is shown once and never appears in Dropbox.
2. **Package:** Open the Dropbox folder  
   `/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/`  
   (synced automatically if Dropbox is installed on the PC).
3. **Install:** Right-click **`Install Forge Telemetry - HOODOO-LAPTOP.cmd`** (or `-BASE` / `-NORTH`) → **Run as administrator** → paste the token at the hidden prompt.

Or from elevated PowerShell:

```powershell
cd "<Dropbox>\Hoodoo Forge\Modules\Forge Monitor\windows-telemetry"
powershell -ExecutionPolicy Bypass -File .\Install-ForgeTelemetry.ps1 -Computer HOODOO-LAPTOP
```

Add `-Python "C:\Path\python.exe"` if Python 3.9+ is not on PATH.

## Where things go

- Collector: `C:\ProgramData\Forge\telemetry\forge_host_telemetry.py`
- Token: `C:\ProgramData\Forge\hoodoo-laptop.token` (or `hoodoo-base.token` / `hoodoo-north.token`) — SYSTEM and Administrators read-only
- State: `C:\ProgramData\Forge\hoodoo-laptop.state.json` (per computer)
- Task: Task Scheduler **Forge Host Telemetry** (at boot, SYSTEM, auto-restart)

## Safety

- Does **not** restart the computer.
- Does **not** stop or change Claude, Cursor, CLO3D, or the existing Forge Monitor.
- **Prevents duplicate identities:** refuses if another `hoodoo-*.token` or foreign `*.state.json` is present.
- **Dry-run** before install; **one live heartbeat** after install to verify connectivity.
- No listening port; no remote commands.

## Verify

```powershell
Get-ScheduledTask 'Forge Host Telemetry' | Get-ScheduledTaskInfo
```

Then **Forge Command → Infrastructure** or **Computers**: hardware telemetry within about a minute. Until then metrics show **not reported**, never zero.

## Remove

```powershell
.\Uninstall-ForgeTelemetry.ps1 -RemoveFiles
```

## Compatibility

Dropbox: `/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/`.  
Protocol: `forge.monitor.v1` + `forge.host.telemetry.v1` on the same API as Forge Monitor.

## Credential configuration

- Tokens are created only by the owner in Forge Command, shown once, prefix `hfm_`.
- Optional file: `-TokenFile "C:\path\token.txt"` then delete the file.
- **Rotate (recommended):** Forge Command → Rotate credential, then on the PC run **`Rotate Forge Telemetry Credential - HOODOO-*.cmd`** as administrator (or `Update-ForgeTelemetryCredential.ps1 -Computer HOODOO-LAPTOP -Rotate`). The script replaces the token atomically, keeps SYSTEM/Administrators read ACLs, verifies one live heartbeat, and does not change task ownership.
- **Re-install:** `Install-ForgeTelemetry.ps1 -RotateCredential` or re-run the install `.cmd` — existing valid tokens are kept; rejected tokens trigger a new prompt (no manual delete).

## If something fails

Diagnostics: `C:\ProgramData\Forge\telemetry-diagnostic-hoodoo-laptop.txt` (per computer).

```powershell
python "C:\ProgramData\Forge\telemetry\forge_host_telemetry.py" --agent-id forge-agent-hoodoo-laptop --computer HOODOO-LAPTOP --diagnose
```

Re-running the installer keeps an existing valid credential and updates collector + task only.
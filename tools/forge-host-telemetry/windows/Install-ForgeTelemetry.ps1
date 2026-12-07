<#
Installs the Forge host telemetry collector on ONE Windows computer under that computer's own identity.

  HOODOO-NORTH -> agent forge-agent-hoodoo-north-telemetry (the existing Forge Monitor registration,
                  forge-agent-51982cd23578, is not touched and keeps its history)
  HOODOO-BASE   -> agent forge-agent-hoodoo-base (registered independently)
  HOODOO-LAPTOP -> agent forge-agent-hoodoo-laptop (owner Cursor workstation)

Run once per computer in an elevated PowerShell. It:
  - copies forge_host_telemetry.py to C:\ProgramData\Forge\telemetry\
  - stores this computer's token (typed at a hidden prompt, or taken from -TokenFile) in
    C:\ProgramData\Forge\<computer>.token, readable only by SYSTEM and Administrators
  - checks the collector with --dry-run (nothing is sent) and then registers the scheduled task
    "Forge Host Telemetry" (starts at boot, restarts itself, runs as SYSTEM, limited rights)

It never restarts the computer and never stops, starts or changes any other program or task, including
Claude, Cursor, CLO3D and the existing Forge Monitor. Re-running it is safe: it replaces only its own task.
#>
param(
  [Parameter(Mandatory)] [ValidateSet("HOODOO-NORTH", "HOODOO-BASE", "HOODOO-LAPTOP")] [string]$Computer,
  [string]$TokenFile,
  [switch]$RotateCredential,
  [string]$Python,
  [string]$BaseUrl = "https://forge.hoodooak.com/api/v1/forge"
)
$ErrorActionPreference = "Stop"
$identities = @{
  "HOODOO-NORTH"  = @{ Agent = "forge-agent-hoodoo-north-telemetry"; Watch = @("CLO3D=CLO3D.exe") }
  "HOODOO-BASE"   = @{ Agent = "forge-agent-hoodoo-base"; Watch = @("Claude=claude.exe", "Cursor=Cursor.exe", "CLO3D=CLO3D.exe") }
  "HOODOO-LAPTOP" = @{ Agent = "forge-agent-hoodoo-laptop"; Watch = @("Cursor=Cursor.exe") }
}
$agent = $identities[$Computer].Agent
if ($env:COMPUTERNAME -ne $Computer) {
  throw "Hostname check failed: this computer is '$env:COMPUTERNAME'. Run Install Forge Telemetry - $Computer.cmd only on $Computer (rename the PC first if needed)."
}
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Open PowerShell as Administrator." }

if (-not $Python) {
  $found = Get-Command python.exe -ErrorAction SilentlyContinue
  if (-not $found) { $found = Get-Command py.exe -ErrorAction SilentlyContinue }
  if (-not $found) { throw "Python 3.9+ was not found. Install it (https://www.python.org/downloads/windows/), then re-run with -Python <path to python.exe>." }
  $Python = $found.Source
}
$home_dir = "C:\ProgramData\Forge"
$target = Join-Path $home_dir "telemetry"
New-Item -ItemType Directory -Force -Path $target | Out-Null
$expectedStateName = "{0}.state.json" -f $Computer.ToLower()
foreach ($other in Get-ChildItem $home_dir -Filter "*.state.json" -ErrorAction SilentlyContinue) {
  if ($other.Name -eq $expectedStateName) { continue }
  throw "Another Forge telemetry state file exists ($($other.Name)). Uninstall the other identity first (Uninstall-ForgeTelemetry.ps1)."
}
foreach ($other in Get-ChildItem $home_dir -Filter "hoodoo-*.token" -ErrorAction SilentlyContinue) {
  $mine = "{0}.token" -f $Computer.ToLower()
  if ($other.Name -ne $mine) {
    throw "Another Forge credential is present ($($other.Name)). This package installs one computer identity only; remove other tokens or uninstall first."
  }
}
$existing = Get-ScheduledTask -TaskName "Forge Host Telemetry" -ErrorAction SilentlyContinue
if ($existing -and -not (Test-Path (Join-Path $home_dir $expectedStateName))) {
  Write-Warning "Scheduled task 'Forge Host Telemetry' exists without a matching state file; it will be replaced for $Computer."
}
$source = @((Join-Path $PSScriptRoot "forge_host_telemetry.py"), (Join-Path $PSScriptRoot "..\forge_host_telemetry.py")) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $source) { throw "forge_host_telemetry.py is not next to this script. Copy the whole windows-telemetry folder." }
Copy-Item -Force $source (Join-Path $target "forge_host_telemetry.py")

$script = Join-Path $target "forge_host_telemetry.py"
$state = Join-Path $home_dir ("{0}.state.json" -f $Computer.ToLower())
$token = Join-Path $home_dir ("{0}.token" -f $Computer.ToLower())

function Set-SecureToken([string]$path, [string]$plain) {
  if (-not $plain.StartsWith("hfm_")) { throw "That does not look like a Forge Monitor token (it starts with hfm_)." }
  $tmp = "$path.new"
  Set-Content -Path $tmp -Value $plain -NoNewline -Encoding ascii
  if (Test-Path $path) { Remove-Item -Force $path }
  Move-Item -Force $tmp $path
  icacls $path /inheritance:r /grant:r "SYSTEM:(R)" "Administrators:(R)" | Out-Null
}
# Check the collector without sending anything. Output goes to files, never through a pipeline, so a traceback or a
# closed pipe cannot be mistaken for a failure. Unreadable metrics are reported per metric and do not fail the check.
$diag = Join-Path $home_dir ("telemetry-diagnostic-{0}.txt" -f $Computer.ToLower())
$watchArgs = @(); foreach ($w in $identities[$Computer].Watch) { $watchArgs += @("--watch", "`"$w`"") }
function Invoke-Collector([string[]]$extra) {
  $o = [IO.Path]::GetTempFileName(); $e = [IO.Path]::GetTempFileName()
  $a = @("`"$script`"", "--agent-id", $agent, "--computer", $Computer, "--state-file", "`"$state`"") + $watchArgs + $extra
  $p = Start-Process -FilePath $Python -ArgumentList $a -Wait -PassThru -NoNewWindow -RedirectStandardOutput $o -RedirectStandardError $e
  $r = [pscustomobject]@{ Code = $p.ExitCode; Out = (Get-Content $o -Raw -ErrorAction SilentlyContinue); Err = (Get-Content $e -Raw -ErrorAction SilentlyContinue) }
  Remove-Item $o, $e -Force -ErrorAction SilentlyContinue
  return $r
}
Write-Host "Checking the collector (nothing is sent)..."
$d = Invoke-Collector @("--diagnose")
$r = Invoke-Collector @("--dry-run", "--once")
@("== diagnose (exit $($d.Code)) ==", $d.Out, $d.Err, "== dry-run (exit $($r.Code)) ==", $r.Out, $r.Err) | Out-File -FilePath $diag -Encoding utf8
$failed = [regex]::Matches($d.Out, "--- (\w+): FAILED") | ForEach-Object { $_.Groups[1].Value }
if ($failed) { Write-Warning ("Unavailable on this computer (reported individually, collection continues): " + ($failed -join ", ")) }
if ($r.Code -ne 0) { throw "The collector could not build its report (exit $($r.Code)). Full output and traceback: $diag" }
Write-Host "Collector check passed. Full diagnostic saved to $diag"

if ($TokenFile) {
  if (-not (Test-Path $TokenFile)) { throw "Token file not found: $TokenFile" }
  Set-SecureToken $token ((Get-Content -Raw -Path $TokenFile).Trim())
} elseif ($RotateCredential) {
  $secure = Read-Host "Paste the one-time token for $agent (input is hidden)" -AsSecureString
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
  Set-SecureToken $token $plain
  $plain = $null
} elseif (Test-Path $token) {
  $probe = Invoke-Collector @("--once", "--token-file", "`"$token`"", "--base-url", $BaseUrl)
  if ($probe.Code -eq 0) {
    Write-Host "Keeping the existing credential at $token (server accepted it)."
  } else {
    Write-Warning "Existing credential was rejected. Paste the current token from Forge Command (Rotate credential if needed)."
    $secure = Read-Host "Paste the one-time token for $agent (input is hidden)" -AsSecureString
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    Set-SecureToken $token $plain
    $plain = $null
  }
} else {
  $secure = Read-Host "Paste the one-time token for $agent (input is hidden)" -AsSecureString
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
  Set-SecureToken $token $plain
  $plain = $null
}

$argsList = @("`"$script`"", "--agent-id", $agent, "--computer", $Computer, "--loop", "--interval", "30",
  "--token-file", "`"$token`"", "--state-file", "`"$state`"", "--base-url", $BaseUrl)
foreach ($w in $identities[$Computer].Watch) { $argsList += @("--watch", "`"$w`"") }
$action = New-ScheduledTaskAction -Execute $Python -Argument ($argsList -join " ")
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Forge Host Telemetry" -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName "Forge Host Telemetry"
Write-Host "Sending one heartbeat to verify connectivity (not a dry run)..."
$verifyArgs = @("--once", "--token-file", "`"$token`"", "--base-url", $BaseUrl)
$live = Invoke-Collector $verifyArgs
if ($live.Code -ne 0) {
  @("== connectivity verify (exit $($live.Code)) ==", $live.Out, $live.Err) | Add-Content -Path $diag -Encoding utf8
  throw "Connectivity verification failed (exit $($live.Code)). Token, network and agent registration were checked; see $diag"
}
Write-Host "Connectivity verified. Installed for $Computer as $agent. The computer was not restarted and no other program was touched."
Write-Host "Verify: Get-ScheduledTask 'Forge Host Telemetry' | Get-ScheduledTaskInfo ; then open Infrastructure in the Forge dashboard."

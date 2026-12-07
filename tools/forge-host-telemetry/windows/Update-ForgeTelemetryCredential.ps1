<#
Replaces the Forge host telemetry credential for one Windows computer without changing task ownership,
file ACL inheritance beyond the standard SYSTEM+Administrators read lock, or any other application.

Use after Forge Command -> Rotate credential. Does not restart the computer.
#>
param(
  [Parameter(Mandatory)] [ValidateSet("HOODOO-NORTH", "HOODOO-BASE", "HOODOO-LAPTOP")] [string]$Computer,
  [string]$TokenFile,
  [switch]$Rotate,
  [string]$Python,
  [string]$BaseUrl = "https://forge.hoodooak.com/api/v1/forge"
)
$ErrorActionPreference = "Stop"
$agents = @{
  "HOODOO-NORTH"  = "forge-agent-hoodoo-north-telemetry"
  "HOODOO-BASE"   = "forge-agent-hoodoo-base"
  "HOODOO-LAPTOP" = "forge-agent-hoodoo-laptop"
}
$agent = $agents[$Computer]
if ($env:COMPUTERNAME -ne $Computer) {
  throw "Hostname check failed: this computer is '$env:COMPUTERNAME'. Run credential update only on $Computer."
}
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  throw "Open PowerShell as Administrator."
}
if (-not $Python) {
  $found = Get-Command python.exe -ErrorAction SilentlyContinue
  if (-not $found) { $found = Get-Command py.exe -ErrorAction SilentlyContinue }
  if (-not $found) { throw "Python 3.9+ was not found. Re-run with -Python <path>." }
  $Python = $found.Source
}
$home_dir = "C:\ProgramData\Forge"
$token = Join-Path $home_dir ("{0}.token" -f $Computer.ToLower())
$script = Join-Path $home_dir "telemetry\forge_host_telemetry.py"
$state = Join-Path $home_dir ("{0}.state.json" -f $Computer.ToLower())
if (-not (Test-Path $script)) { throw "Collector not installed. Run Install-ForgeTelemetry.ps1 first." }

function Set-SecureToken([string]$path, [string]$plain) {
  if (-not $plain.StartsWith("hfm_")) { throw "That does not look like a Forge Monitor token (it starts with hfm_)." }
  $tmp = "$path.new"
  Set-Content -Path $tmp -Value $plain -NoNewline -Encoding ascii
  if (Test-Path $path) { Remove-Item -Force $path }
  Move-Item -Force $tmp $path
  icacls $path /inheritance:r /grant:r "SYSTEM:(R)" "Administrators:(R)" | Out-Null
}

$plain = $null
if ($TokenFile) {
  if (-not (Test-Path $TokenFile)) { throw "Token file not found: $TokenFile" }
  $plain = (Get-Content -Raw -Path $TokenFile).Trim()
} elseif ($Rotate -or -not (Test-Path $token)) {
  $secure = Read-Host "Paste the one-time token for $agent (input is hidden)" -AsSecureString
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
} else {
  $probe = & $Python $script --agent-id $agent --computer $Computer --once --token-file $token --state-file $state --base-url $BaseUrl 2>&1
  if ($LASTEXITCODE -eq 0) {
    Write-Host "Existing credential at $token is still accepted by the server. Use -Rotate to replace it anyway."
    exit 0
  }
  Write-Warning "Existing credential was rejected. Paste the rotated token from Forge Command."
  $secure = Read-Host "Paste the one-time token for $agent (input is hidden)" -AsSecureString
  $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
}
Set-SecureToken $token $plain
$plain = $null
$live = Start-Process -FilePath $Python -ArgumentList @(
  "`"$script`"", "--agent-id", $agent, "--computer", $Computer, "--once",
  "--token-file", "`"$token`"", "--state-file", "`"$state`"", "--base-url", $BaseUrl
) -Wait -PassThru -NoNewWindow
if ($live.ExitCode -ne 0) { throw "Connectivity verification failed (exit $($live.ExitCode))." }
$task = Get-ScheduledTask -TaskName "Forge Host Telemetry" -ErrorAction SilentlyContinue
if ($task) { Start-ScheduledTask -TaskName "Forge Host Telemetry" | Out-Null }
Write-Host "Credential updated for $Computer ($agent). Scheduled task unchanged; next loop uses the new token."
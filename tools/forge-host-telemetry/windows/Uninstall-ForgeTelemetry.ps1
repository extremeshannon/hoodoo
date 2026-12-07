<# Removes only the "Forge Host Telemetry" task and, with -RemoveFiles, the collector files and this computer's token. Does not restart anything or touch other programs, tasks or the Forge Monitor. #>
param([switch]$RemoveFiles)
$ErrorActionPreference = "Stop"
if (Get-ScheduledTask -TaskName "Forge Host Telemetry" -ErrorAction SilentlyContinue) {
  Stop-ScheduledTask -TaskName "Forge Host Telemetry" -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName "Forge Host Telemetry" -Confirm:$false
}
if ($RemoveFiles) {
  Remove-Item -Recurse -Force "C:\ProgramData\Forge\telemetry" -ErrorAction SilentlyContinue
  Remove-Item -Force ("C:\ProgramData\Forge\{0}.token" -f $env:COMPUTERNAME.ToLower()), ("C:\ProgramData\Forge\{0}.state.json" -f $env:COMPUTERNAME.ToLower()) -ErrorAction SilentlyContinue
}
Write-Host "Forge Host Telemetry removed. The registration stays in Forge for audit; revoke its token on the Agents page if it is no longer wanted."

<#
Installs the Forge host telemetry collector as a Windows scheduled task that starts at boot, before any
user signs in, and restarts itself if it exits. Run once in an elevated PowerShell. It does not restart
the computer and does not touch Claude, Cursor, CLO3D or any other application.

  .\install-windows.ps1 -AgentId forge-agent-hoodoo-base -Computer HOODOO-BASE `
      -Python "C:\Python312\python.exe" -TokenFile "C:\ProgramData\Forge\hoodoo-base.token" `
      -Watch "Claude=claude.exe","Cursor=Cursor.exe","CLO3D=CLO3D.exe"

The token file is created by the owner from the Agents page (the credential is shown once). This script
restricts the file to SYSTEM and Administrators.
#>
param(
  [Parameter(Mandatory)] [string]$AgentId,
  [Parameter(Mandatory)] [string]$Computer,
  [Parameter(Mandatory)] [string]$Python,
  [Parameter(Mandatory)] [string]$TokenFile,
  [string[]]$Watch = @(),
  [string]$BaseUrl = "https://forge.hoodooak.com/api/v1/forge"
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path $TokenFile)) { throw "Token file not found: $TokenFile" }
icacls $TokenFile /inheritance:r /grant:r "SYSTEM:(R)" "Administrators:(R)" | Out-Null
$script = Join-Path $PSScriptRoot "forge_host_telemetry.py"
$state = "C:\ProgramData\Forge\$Computer.state.json"
$argsList = @("`"$script`"", "--agent-id", $AgentId, "--computer", $Computer, "--loop", "--interval", "30",
  "--token-file", "`"$TokenFile`"", "--state-file", "`"$state`"", "--base-url", $BaseUrl)
foreach ($w in $Watch) { $argsList += @("--watch", "`"$w`"") }
$action = New-ScheduledTaskAction -Execute $Python -Argument ($argsList -join " ")
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Forge Host Telemetry" -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName "Forge Host Telemetry"
Write-Host "Installed. Verify with: Get-ScheduledTask 'Forge Host Telemetry' | Get-ScheduledTaskInfo"

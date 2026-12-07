@echo off
rem Run as administrator after rotating HOODOO-NORTH telemetry in Forge Command.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Update-ForgeTelemetryCredential.ps1" -Computer HOODOO-NORTH -Rotate
pause
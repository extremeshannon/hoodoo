@echo off
rem Run as administrator after rotating HOODOO-BASE in Forge Command.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Update-ForgeTelemetryCredential.ps1" -Computer HOODOO-BASE -Rotate
pause
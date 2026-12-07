@echo off
rem Run as administrator after rotating HOODOO-LAPTOP in Forge Command.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Update-ForgeTelemetryCredential.ps1" -Computer HOODOO-LAPTOP -Rotate
pause
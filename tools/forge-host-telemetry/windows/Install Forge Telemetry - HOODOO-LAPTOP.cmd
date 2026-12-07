@echo off
rem Right-click and choose "Run as administrator". Installs Forge Host Telemetry for HOODOO-LAPTOP only.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-ForgeTelemetry.ps1" -Computer HOODOO-LAPTOP
pause
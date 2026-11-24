@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0open-code-strata.ps1" -Project "%~1"
if errorlevel 1 pause

@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\runtime\open-code-strata-kali.ps1" -Project "%~1"
if errorlevel 1 pause

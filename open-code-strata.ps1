param([string]$Project)
& (Join-Path $PSScriptRoot 'scripts\runtime\open-code-strata.ps1') -Project $Project

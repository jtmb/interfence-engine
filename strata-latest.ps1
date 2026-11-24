param([ValidateSet('Start','Status','Unload','Stop')][string]$Action='Start')
& (Join-Path $PSScriptRoot 'scripts\runtime\strata-latest.ps1') -Action $Action

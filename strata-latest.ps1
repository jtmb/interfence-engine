param([ValidateSet('Start','Status','Unload','Stop','Serve')][string]$Action='Start')
& (Join-Path $PSScriptRoot 'scripts\runtime\strata-latest.ps1') -Action $Action

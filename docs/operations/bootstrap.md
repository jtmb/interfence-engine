# Strata bootstrap

Bootstrap verifies the existing controller without loading the model. Read-only
preflight:

```powershell
$py = 'D:\Codex\strata\candidate-0.1.52\control\python\python.exe'
& $py -B scripts/runtime/monitor_bootstrap.py
```

It verifies the configured endpoint and authenticated telemetry, but no browser
claim follows from this check alone.

## Codex browser gate

Use only the Codex in-app browser at the reported monitor URL. Do not use
Chrome/Brave, native desktop input or an external browser opener. Preserve a
saved login. If an API key is required, use the existing protected Strata key
only through the helper's in-memory `--credential-stdout` mode after the page
requests the exact configured origin. Never print, log, screenshot or put the
key in a URL or configuration.

Return to Monitor and verify that the authentication warning is gone and
telemetry is visible. If browser access or authentication is unavailable, report
bootstrap incomplete rather than substituting an external browser or backend-only
check.

## Completion

Do not load a model for dashboard setup. When idle, run
`strata-latest.ps1 -Action Unload` and verify `loaded:false` and visible Monitor
`Unloaded`. Preserve pre-existing active work and report it as the lifecycle
exception. The regular CPU checks are in [usage](usage.md).

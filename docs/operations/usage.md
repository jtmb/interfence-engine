# Using Strata on Windows

Start with [status](status.md), then use the controller only through the owned
launchers. For Kali, use `OpenCode Strata Kali.cmd` or follow
[opencode-kali](opencode-kali.md).

```powershell
.\strata-latest.ps1 -Action Status
.\strata-latest.ps1 -Action Serve
.\strata-latest.ps1 -Action Unload
.\strata-latest.ps1 -Action Stop
```

`Serve` starts the shared controller unloaded; `Start` loads the selected
catalog model. `Unload` frees the model while keeping the service available;
`Stop` also closes the owned HTTP supervisor. Controls refuse active requests and
unverified ownership. The endpoint is `http://192.168.0.13:8082`, authenticated
with the existing protected DPAPI key.

Runtime and private results live under `D:\Codex\strata`; permanent model data
remains under `F:\Strata-data`. CPU-only checks on Windows:

```powershell
$py = 'D:\Codex\strata\candidate-0.1.52\control\python\python.exe'
& $py -B scripts/checks/check_repository.py
```

# OpenCode in Kali

Kali runs the native OpenCode client against the Windows Strata controller.
The Windows inference service remains on `D:\Codex\strata`; no model copy, extra
drive or mount is required.

Open the launcher **OpenCode Strata Kali.cmd** or run inside Kali:

```bash
opencode
opencode run --model llamacpp/cybertiel-35b 'Your coding request'
```

The client uses its default user paths and credential store. The provider points
to `http://192.168.0.13:8082/v1`, with the `/v1` suffix retained. Manage
credentials only through native OpenCode authentication; never put the Windows
controller key in source or configuration.

The CyberTiel alias is registered in Ubuntu and Kali OpenCode. It was qualified
by real read/edit/shell workflows, saved-session reopening, cancellation/retry
and exact unloading. The current details and rollback are in
[the CyberTiel integration record](2026-11-08-cybertiel-opencode-integration.md).

After a provider or plugin change, reload OpenCode only when idle. Preserve other
providers, sessions and native settings.

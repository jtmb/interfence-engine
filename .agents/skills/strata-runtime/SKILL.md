---
name: strata-runtime
description: Change or inspect Strata Windows service lifecycle, installed profiles and OpenCode launch integration while preserving exact process ownership and model settings.
---
# Strata runtime

Read `docs/operations/usage.md`, `docs/operations/status.md` and root AGENTS before
runtime work. The root launchers forward to `scripts/runtime/`; start_runtime.py
must stay beside the runtime PowerShell implementation. Runtime/config/state live
at D:\Codex\strata, model data at F:\Strata-data. Do not operate retired Lean.

For bootstrap or monitor readiness, follow `docs/operations/bootstrap.md`. Use the
Codex in-app browser only, preserve its saved login, and reuse the existing DPAPI
key through the helper's in-memory pipe only when authentication is needed. The
user authorized this destination and rejected Chrome/Brave; do not repeat the
authentication handoff or use native desktop input. Verify visible metrics and
the final unloaded/active-workload exception separately from backend readiness.

Status is read-only. Start loads the model and requires current model/GPU scope.
Unload/Stop must authenticate the existing endpoint and validate recorded PID,
creation time, executable and config. Refuse in-flight work or unknown descendants;
never kill an unrelated process or trust a stale PID. Preserve the user's key and
AppData; set runtime caches only in process-scoped D: locations.

Preserve IQ1_M/Huihui/MTP, context 131072, reserve0 and <=4GiB copied experts.
A profile change needs the benchmark and tradeoff gates in
`docs/benchmarks/protocol.md`; source/build success does not qualify an upgrade.
Capture the exact before hash and recovery source before replacement. Preserve
original configuration bytes and unique failure evidence. Stage changes separately,
verify actual native lifecycle behavior when authorized, and report untested gates.

Run `scripts/checks/check_repository.py` for CPU-only path/syntax checks. Do not
invoke old staging, retirement or rejected diagnostic scripts. Reconcile all new
scratch using ownership, regeneration and positive process-retirement evidence.

For Kali, read `docs/operations/opencode-kali.md`. The user selected the default
OpenCode V2 install and user-state paths inside the existing Kali distro: do not
redirect them to D: or create drives/mounts. Strata inference remains on Windows.
Use native OpenCode credential commands; never edit its credential SQLite directly
or put the Windows key in source, logs, argv or the provider example. A functional
runtime request does not lift the separate TPS benchmark hold.

For OpenCode lifecycle changes, read `plugins/strata/README.md` and run
`node --test plugins/shared/lifecycle.test.js` without loading the model. Keep the
provider and plugin endpoint equal, default idle timeout300 seconds (0 disables),
stream/cancellation leases and global busy checks. Native plugin admission and
load/unload behavior require a separate authorized functional check; tests alone
do not prove installed OpenCode compatibility. Preserve native credentials.

For tool-recovery changes, read the dated edit-recovery operation report and run
all `plugins/hey-dummy/core/*test.js plugins/hey-dummy/features/*/*test.js plugins/shared/*test.js plugins/local-status/*test.js plugins/strata/*test.js` files. Trace failed tool feedback through the actual
protocol before blaming a model, and verify real file progress rather than CLI
success. Keep tool definitions intact; apply recovery tool choice and reasoning
to the final HTTP body. Explicitly reload the idle native client after source
edits and verify its recovery contract. Preserve failed candidates and user work.

For general/custom tools, read the general-tool-recovery operation report. Use
the common execution hooks, including late registrations and Code Mode, without
a tool-name coverage allowlist. Explicit failure contracts and reported progress
matter; do not guess errors from arbitrary document text. The explicit
`scripts/checks/verify_opencode_tools.py` harness is CPU-only and uses a scripted
local provider; it is not real-model quality or TPS acceptance. Preserve fixture
failures, native permissions, per-session state separation and bounded recovery.

For tool-call text instead of execution, read the tool-call-formation operation
report. Distinguish the advertised top-level function from Code Mode namespace
members; never promote printed text/code directly into an executable call. Test
native pre-idle continuations and durable terminal outcomes. In OpenCode 2.2.1 an
idle-hook defect can be followed by a successful idle event; an error substring
or CLI exit alone does not qualify the recovery boundary.

## Three-model controller

Read docs/operations/models.md before migration or switching. Run
scripts/runtime/migrate_controller.py only when native OpenCode and Strata are
idle; the helper refuses active user work. Port8082 owns one backend19082. Check
actual model identity, queue/stream lifetime and positive engine retirement.
Keep the current default, 300-second idle timeout and native credentials.
Monitor reads never load a model or extend idle time. The pinned Windows AMD
ADL/PDH reader reports actual adapter memory; unsupported PCIe throughput stays
unavailable. Qualify the OpenCode ./tui export and footer in the native client.
Qwen3.6 uses its GGUF tokenizer and integrated MTP; its automatic CPU expert pool
is separate from Coder's copied-expert budget. Never reuse family-specific flags.

Exercise the generating state, not just idle rendering: OpenCode2.2.1 foreground
feedback colors live at `context.theme.text.feedback.success.base`. Using a root
`theme.feedback` crashes only when generation starts. The explicit real-model
`verify_runtime_models.py` harness captures live120/60-column footer frames and
queued switches; preserve failed frames and do not mistake a message's wall-clock
rate for the plugin footer. The controller's small monitor overlay labels unsupported
PCIe transfer speed without changing the installed upstream asset or inventing zero.

For the Hey Dummy split, read plugins/README.md. Hey_Dummy! owns guidance only;
three provider plugins register per-location scope and one local-status TUI owns
the fixed-width cell. Never force logprobs into an LM Studio tools+stream request.
Its loaded-only tokenizer helper measures emitted text, not network chunk count.
Native load/unload leaves LM Studio saved profiles and external instances intact.
Run configure-local-plugins.py after Kali setup; preserve the paused benchmark hold.

# Static CPU / dynamic Vulkan bridge - 2026-11-11

## Result

The existing static CPU build can load the pinned Vulkan DLL through
`ggml_backend_load()` and execute a real GPU graph. This removes the need for a
shader/DLL rebuild merely to start GPU MTP qualification.

The bounded bridge passes **576 numeric comparisons** against both native CPU
and independent Python references, plus **34,816 exact Q8 packed-byte checks**.
Maximum independent absolute error is **0.0000390498648**, below the unchanged
**0.002** gate. Both active rows and unused cache padding are checked; read-only
inputs remain byte-identical.

**This is a prerequisite, not GPU MTP processing or recovery acceptance.** It
does not call `common_speculative_process()`/`draft()`, instantiate GPU
`llama_context` owners, use the llama scheduler, or restore device state.
Production and retries remain unchanged. Live-model savings and sustained
ejection prevention are still unproven.

## What actually ran

- Static CPU GGML metadata and its independent native CPU backend control.
- Explicit loading of the existing owned `ggml-vulkan.dll`, SHA256
  `d98227226468d8e728b59734bd020f5c4a8c94bb6f7ff67985d10bb8a1556dcf`.
- Physical RX 7900 XT identity matched against guarded native telemetry; observed
  module paths and hashes match the pinned runtime, with no `llama.dll` loaded.
- A real Vulkan buffer owned by that device, **51,488 visible buffer bytes**,
  and six supported compute operators submitted directly to the Vulkan backend.
  This is actual device execution, not just DLL enumeration.
- Host-combined synthetic token-table/hidden inputs, exact Q8 K/V writes, padded
  256-row attention with two query heads / one KV head, and a logits projection.
  These mirror operator requirements of the next MTP fixture, not learned weights.
  Native token lookup and MTP hidden-state ownership are not tested here.
- Synchronized readback, graph-buffer retirement, backend retirement, explicit
  registry unload, observed Vulkan DLL absence, then native exit0 and empty Job.

The buffer byte count is **not driver/host commitment accounting or memory
savings**. The 256MiB admission allowance and 64MiB individual graph-buffer bound
are explicit fixture limits, not a bound on all driver/pipeline allocations.
Unchanged 2GiB host / 1GiB GPU cushions plus the allowance, existing resource and
hardware/telemetry guards, and 200MB emergencies protect the owned run.
User workloads stayed running. No benchmark rate is claimed.

## Dense cancellation gate remains open

Read-only source audit confirms the current optional Vulkan abort registration
is fixture-gated and sparse-cache-specific. `strata_sparse_cache_admit()` returns
success for graphs with no sparse caches **before** its callback checks. Exporting
an abort procedure therefore does not establish an effective dense-MTP boundary.

No abort2 was fabricated, callback behavior patched, unsupported rollback enabled,
or arbitrary native error reclassified as transient. The CPU checkpoint adapter
still refuses GPU owners. This test does not qualify allocation-failure atomicity,
in-flight abort, unknown driver outcomes or actual server cancellation/recovery.

## Evidence and preservation

Private root: `D:\Codex\strata\model-setup\2026-11-11-vulkan-bridge-v1`.
`build-receipt.json`, `native-result.json`, `dense-abort-source-audit.json` and
`CPU-verification.json` separate build, native execution, source audit and CPU
evidence. Native result is
`passed_static_dynamic_Vulkan_operator_bridge_not_MTP_recovery`.

Only a new standalone fixture and a gated root-CMake append were added to the
native workspace. The existing static dependencies were reused; no Vulkan shader,
engine/header or runtime DLL was changed. The previous CMake bytes and all earlier
MTP executables/results remain preserved. Never rerun old builders over receipts.

**37 focused CPU checks pass**, including benchmark-analysis tests; this is not a
new full-suite result. Repository checks pass202 Python /20 skills /22 PowerShell.
Saved-result reanalysis also refuses seven deliberate evidence corruptions:
packed data, padding, numeric drift, nonfinite output, foreign buffer ownership,
false recovery claims and a changed tolerance. The GPU run was not repeated.

`final-verification.json` confirms all214 protected hashes and25 active deployed
module hashes unchanged, exact prior source pins reconciled through the retained
CMake backup, and all runtime DLLs unchanged. The replaced paused goal and original
model failure remain intact. Final authenticated state is idle/unloaded, no private
listener. After positive retirement,87,388 bytes of this fixture's private,
regenerable AMD cache and four empty temporary directories were removed; no global
driver or user cache was touched. The reusable build and durable receipts remain.
No model/goal/service/profile/settings/workload action, commit, push or CI occurred.

## Next concrete gate

Use the qualified explicit-module route for a fixture-only GPU model-placement
initializer, then execute actual target/draft MTP contexts against the independent
CPU control. Require device cache/recurrent ownership, scheduler/operator evidence,
exact packed bytes derived from actual inputs, unchanged numeric gates, and
state-preserving refusal of unsupported checkpoints. Only then implement and
qualify device-state/cancellation and real server request ownership contracts.
Do not enable production retries or load the unchanged failed model on bridge
success alone. No user-only decision, credential or manual action blocks this work.

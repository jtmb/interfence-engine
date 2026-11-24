# Sparse Q8 attention gate — 2026-11-11

> Newer result: [attention corrections and bounded Q8 lifecycle pass](2026-11-11-attention-correctness-q8-lifecycle.md).
> All original failed sources/binaries/receipts below remain immutable; neither
> the corrected synthetic result nor sparse backing is live-model acceptance.

> Follow-up: [exact input readbacks and attention-only isolation](2026-11-11-attention-input-dispatch-isolation.md)
> verify22 input tensors and pass1,536 native CPU references on the literal GPU
> bytes. Single-op GPU attention still fails, including the original owned DLL.
> Original failures below remain; no sparse/model qualification follows.

## Outcome: dense attention reference failed; no sparse/model qualification

The new Q8 fixture **did not pass**. GPU Q8 writes/gathers and packed-byte checks
reached the attention gate successfully, but the first dense attention result
failed the independent softmax reference. Diagnostic controls also failed with
materialized dense Q8 and F32 K/V. No sparse Q8 execution, cache-lifecycle pass,
new dense/sparse memory-benefit comparison or full-model load followed.

This is a newly preserved correctness blocker, **not a cause established for the
earlier RAM/commit stops**. It does not imply every model attention call is wrong.
The GPU fixture graph, query/mask transfers/state, native kernel, code generation
and driver remain possible causes. A subsequent native CPU control passes the
same logical attention inputs/API contract and mathematical oracle (below).
Sparse backing, quantized storage and padded stride
cannot be the sole explanation when a materialized F32 control also fails.

The original sparse Vulkan DLL, F32 fixture source/binary and all version2 runtime
pins are unchanged. Ordinary clients still use the25-file recovery-accounting
deployment. Nothing was promoted, no emergency was weakened and no user workload
or replaced goal was changed. **Ejection prevention remains unresolved.**

## Declared test contract

`native_sparse_q8_probe.cpp` is a separate executable/target, linked to the existing
isolated backend. Both adapters would retain256MiB logical capacity, Q8_0 storage
and GPU placement. The bounded test uses separate K/V regions, disjoint selected
rows, I64 write indices and I32 gather indices. It checks:

- GPU quantized bytes against `ggml_quantize_chunk` and gathered values against
  exactly representable independent binary-rational input values. Every block
  has maximum127/64, so Q8 scale1/64 is exact: no quantization tolerance is hidden.
- 32-token attention views with a two-row padded stride,64-wide heads, four
  queries, two query heads/one cache head, and F16 masks with12–15 valid tokens.
- A double-precision CPU dot/softmax/value sum, checking all512 output scalars
  against a predeclared **0.002 absolute tolerance**.
- New-page zeroing and old-byte preservation before/after distant growth;
  packed-row save, full live-page clear, restore and **read-only** recomputation
  retaining the pre-clear output hash. These lifecycle stages were implemented
  but **not reached** after attention failed; they are not validated results.

The runner adds the explicit `ggml-q8` protocol. Evidence validation requires
unchanged Q8/stride/tolerance metadata, complete numeric checks, monotonic counters
and saved/cleared/restored state without silently changing backing. CPU tests of
these requirements do not prove the native lifecycle works.

## Failure-preserving progression

1. First build failed because the standalone fixture accessed opaque
   `ggml_cgraph` fields. Version2 uses public `ggml_graph_n_nodes`/`ggml_graph_node`;
   original failed source/log/manifest are retained. No GPU execution occurred in
   that compile failure.
2. Dense version2 passed its packed Q8/gather checks, then failed attention. Its
   failed result and positive Job retirement remain. Sparse was not started.
3. Version3 added full actual/reference scalar diagnostics without changing the
   input, tolerance or native backend. Dense attention still failed; the original
   version2 source and executable are preserved separately.
4. Version4 added materialized Q8 and F32 attention controls **without removing
   or weakening the failing padded path**. All three paths fail the same oracle.
   Version3 source/executable and all earlier receipts remain.

The three GPU executions each had fresh2GiB RAM/commit plus260MiB and1GiB GPU
plus260MiB admission, unchanged200MB emergencies, telemetry/hardware guards, an
exact owned Job and180s bound. No coordinator build/test ran concurrently with
their paired counters. Each stopped at the first `verify` phase, so host counters
from completed setup phases are **not a successful Q8 treatment comparison**.

## Reproduced numeric witness

`analyze_q8_attention.py` reads the saved version4 stderr, reconstructs the input
and all512 mathematical references independently, and validates complete unique
coordinates. It also tests the componentwise convex hull: a correct masked
softmax-weighted V sum cannot exceed that component's valid input range.

| Path | Scalars outside0.002 tolerance | Maximum absolute error | Scalars outside V-component convex hull |
| --- | ---: | ---: | ---: |
| Padded Q8 cache | 505/512 | 65,505.984375 | 234 |
| Materialized Q8 | 508/512 | 65,505.984375 | 232 |
| Materialized F32 | 506/512 | 2.911101 | 75 |

For example, valid V column0 is constantly1.984375, so every correct output for
that column must be1.984375. The diagnostic records a padded/materialized Q8
output of−65504 for one such coordinate. This is not a marginal error that can
be accepted by relaxing tolerance or switching to a passing subset.

The first read-only analyzer attempt rejected nine-significant-digit printed
errors near65506 because an absolute1e-5 *display-consistency* check was too tight.
The exception/diagnosis is recorded separately. The corrected parser accounts for
display rounding only; it still reproduces mathematical references within1e-9,
uses the original0.002 acceptance threshold and classifies every large discrepancy
as failure. No GPU replay was needed for that parser correction.

## Next gate

### Independent native CPU control

`native_attention_cpu_control.cpp` builds as a separate small executable, linking
only `ggml-base` and loading the exact pinned CPU backend DLL. It asserts that
neither `ggml.dll` nor the Vulkan DLL was loaded, uses unchanged Q8/F32 inputs,
dimensions/masks and0.002 tolerance, and positively retires its owned Job.

```text
Q8_0:512 references,0 failed,max absolute error0.000104767009
F32: 512 references,0 failed,max absolute error0.000000238419
exit0;job_retired=true;CPU_only=true
```

This supports the independent oracle and API/layout interpretation. It narrows
the mismatch to GPU execution or GPU-specific fixture wiring/state; it does not
yet distinguish transfer corruption, graph synchronization, pipeline/kernel,
codegen or driver causes. It is not model inference or a native sparse/Q8 pass.
The control's first compilation hit a Windows `max` macro conflict; `NOMINMAX`
fixed that build-only issue. Failed source/log and the narrow correction receipt
remain preserved; no numeric condition changed.

Do not launch the sparse attention pair or load a model against this failed dense
reference. Next isolate the dense attention path with readback-verified Q/K/V/mask
inputs and the now-passing native CPU control, then inspect the first divergent
native stage. Keep original inputs, tolerance, failed witnesses and the padded
path; do not substitute different shapes/precision merely to obtain a pass.
After repairing the actual fixture/native cause, rerun a separately versioned
dense/sparse pair and all cache-lifecycle stages. High-level llama routing,
cancellation/pressure handling and sustained guarded inference are later gates.

Private root: `D:\Codex\strata\model-setup\2026-11-11-sparse-kv-q8-v1`.
Current **diagnostic-only** fixture manifest: `q8-build-v4.json`. The initial
`q8-build.json` remains failed, and `q8-dense-v2`,
`q8-dense-diagnostic-v3`, `q8-dense-controls-v4` each retain a failed `result.json`
and original stderr/censuses. `typed-attention-failure-analysis-v2.json` pins the
saved trace and numeric findings. The earlier F32 manifest remains
`...\2026-11-11-sparse-kv-native-v1\sparse-build-v2.json`; its binaries were not
replaced to build the new executable.

Current-source CPU suite: **304 passed,one deliberate ownership skip (305
scheduled)**. These include saved-evidence failure-admission tests, not passing
GPU attention. The1,024 native CPU numeric checks above are separate evidence.
The historical28 frozen-declaration refusals and all new native failures remain.

Final checks pass142 Python syntax files /20 skills /22 PowerShell files. All214
protected hashes and25 deployed module hashes match, including the original model
commit-stop report. The prior sparse DLL/F32 source and runtime pins still match;
all failed Q8 source/executable versions and build exceptions are preserved.
Three failed GPU Jobs and the passing CPU-control Job retired, and their exact
PIDs are absent. The12 completed setup censuses have no unknown allocation charge;
they do not cover the failed compute phase or establish a Q8 memory reduction.
Final controller is idle/unloaded with no private backend listener. Replaced goal
ID/objective/status/budget remain unchanged, and CPU test outputs are verified
absent. Reusable declared builds remain for the first-divergence investigation;
no broad cleanup, publication, commit, push or CI occurred.

# Attention input and dispatch isolation — 2026-11-11

> Follow-up: [subgroup and MMQ conversion-order corrections](2026-11-11-attention-correctness-q8-lifecycle.md)
> now pass the same single-op GPU oracle and bounded dense/sparse Q8 lifecycle.
> The original failures below remain unchanged; this is still not model/ejection
> acceptance or a high-level llama sparse-cache route.

## Outcome

**GPU input corruption is excluded in the checked byte ranges; attention output
is the first observed divergence.** All22 input snapshots reproduce exactly,
ten read-only inputs remain unchanged across graph execution, and literal replay
of the captured bytes on native CPU passes1,536 references. Minimal GPU graphs
containing only attention still fail, including with the **original owned Vulkan
DLL**. No model load, sparse Q8 qualification or resource-saving acceptance occurs.

This narrows a correctness blocker encountered while qualifying sparse backing.
It is **not the diagnosed cause of the original RAM/commit emergencies**, proof
that every model/shape fails, or an ejection fix. API-visible bytes do not prove
which bytes a shader descriptor/instruction actually reads. Dispatch constants,
bindings, pipeline specialization, kernel/codegen and driver remain open.

## Exact readback rather than input reconstruction alone

Version5 of the separate Q8 fixture retains the failed version4 inputs, shape,
precision, mask, cache layout, output oracle and0.002 absolute tolerance. It adds
bounded evidence capture through `native_attention_capture.hpp`:

- Before and after the graph: query, mask, K/V write values, I64 write indices,
  I32 gather indices and materialized Q8/F32 K/V (ten tensors each time).
- After the graph: both padded Q8 K/V spans, including zero holes, and complete
  outputs of padded Q8/materialized Q8/materialized F32 attention.
- Every checked input compares byte-for-byte against the original host bytes.
  The read-only Python analyzer independently reconstructs Q8 blocks, float
  values, masks, indices and stride padding; internally consistent hashes alone
  cannot turn corrupted data into a pass.

The50 small binary/metadata files contain **79,656 captured binary bytes**.
Each tensor has a1MiB ceiling, an owned per-run directory and refusal to overwrite
an existing capture. This is a synthetic fixture facility, not a general model
memory reader. All22 input records pass; all ten before/after pairs are identical.
Padded Q8 views retain `[64,32,1,1]` shape and136-byte row stride.

The dense version5 run still fails at attention and positively retires its Job.
That failed receipt stays failed. Readbacks introduce extra observation/sync, so
the resulting numeric variation is not used as a performance or memory saving.

## Replay of the actual captured bytes on native CPU

The CPU-only executable now accepts the capture directory. It loads the literal
query/mask/Q8/F32 bytes, preserves the padded Q8 strides, and checks that they equal
the earlier passing control's logical data. It dequantizes the captured K/V for
the independent dot/softmax reference, without substituting regenerated inputs
for native compute. CPU K/V/Q/mask hashes are cross-checked with the GPU files.

| Captured path | Native CPU reference checks | Failures | Maximum absolute error |
| --- | ---: | ---: | ---: |
| Padded Q8 | 512 | 0 | 0.000104767009 |
| Materialized Q8 | 512 | 0 | 0.000104767009 |
| Materialized F32 | 512 | 0 | 0.000000238419 |

The CPU executable loads only the pinned CPU DLL/ggml-base; it asserts that no
Vulkan DLL or `ggml.dll` was loaded. Its owned Job retired. This supports the
oracle/API/input-layout interpretation, not GPU acceptance or model inference.

## Attention-only GPU graphs and original-DLL control

`native_attention_gpu_replay.cpp` uses the captured bytes in **one attention
operation per graph**, with no cache writes, gathers, sparse buffer, or256MiB
persistent cache. Each input is read back before and after compute. Dimensions,
Q8/F32 types, masks, default accumulation policy and0.002 oracle remain unchanged.
The executable reports all three declared path outcomes; no failed path is hidden.

| Native runtime /path | Failed scalars /512 | Maximum absolute error |
| --- | ---: | ---: |
| Isolated rebuilt DLL /padded Q8 | 503 | 65,505.984375 |
| Isolated rebuilt DLL /materialized Q8 | 501 | 65,505.984375 |
| Isolated rebuilt DLL /materialized F32 | 507 | 95.421875 |
| Original owned DLL /padded Q8 | 508 | 65,505.984375 |
| Original owned DLL /materialized Q8 | 501 | 65,505.984375 |
| Original owned DLL /materialized F32 | 507 | 131.839767439 |

All inputs remain byte-identical. In the rebuilt single-op run, the first padded
Q8 mismatch is coordinate `[batch0,head0,column0]`: **1.1171875 instead of
1.984375**. Valid V values at that column are constant1.984375. The materialized
F32 result at the same coordinate is−93.4375. These are not rounding-level misses.
Read-only analysis reconstructs all1,536 references from saved single-op traces.

For the original-DLL control, the standalone executable and all captured bytes
are identical; the original owned runtime is selected read-only. `ggml-base.dll`
and `ggml.dll` hashes match between the two runtimes, holding imported ABI inputs
constant. All original runtime manifest pins are verified. **No original DLL is
overwritten and no production route changes**. This excludes candidate-only sparse/
workspace hooks as the sole explanation, not every possible shared native cause.

Both GPU single-op results remain `failed_numeric_reference`, exit1, positively
retired with no watchdog abort. The fixed synthetic shape is not silently marked
unsupported or changed to obtain a passing subset. The60s owned diagnostic and
fresh2GiB host/1GiB GPU cushions plus260MiB,200MB emergencies, telemetry/hardware
checks and controller-work priority remain. No coordinator build/test overlaps
the GPU runs; all workloads remain open.

## Next action and acceptance boundary

Inspect actual native attention dispatch constants, selected specialization,
descriptor offsets/ranges and first output-store behavior for the minimal failing
coordinate. Do not replay unchanged tests, change shapes/precision to force a
pass, or blame host input transfer after these exact-byte checks. The evidence
does not yet distinguish binding, kernel, compiler or driver behavior.

Only after a source-backed correctness repair can the dense/sparse Q8 pair,
clear/save/restore, cancellation/pressure and full llama cache integration proceed.
There is no new material live-model reduction or sustained guarded inference.
All original emergency/failure witnesses and the replaced paused goal remain.

Private root: `D:\Codex\strata\model-setup\2026-11-11-sparse-kv-q8-v1`.
`q8-build-v5.json` is the current diagnostic fixture manifest; old version4 source/
executable and CPU-control source/executable are retained under `before-v5-*` /
`before-replay-*`, not rewritten to match new binaries. Key receipts:

- `q8-dense-readback-v5/result.json` and `capture/`, `readback-v5-analysis.json`.
- `cpu-control/build-receipt-v3.json`, `replay-v3.result.json` and stdout.
- `gpu-single-op/build-receipt.json`, `literal-gpu-v1/result.json`.
- `gpu-single-op/original-build-reference.json`, `literal-original-v1/result.json`.
- `input-dispatch-isolation.json` links the exact readback/CPU/isolated-GPU evidence.

Ordinary runtime remains `recovery-accounting-2026-11-10`. Original model assets,
saved settings, precision/context/KV/MTP/placement/sampling/threads, credentials,
user workloads and completed project work are preserved. No model/goal action,
controller restart, production deployment, commit, push, publication or CI occurs.

Final verification: **309 source CPU tests passed,one deliberate ownership skip
(310 scheduled)**; repository145 Python syntax files /20 skills /22 PowerShell
files pass. The1,536 native CPU references are separate from those tests, and
none of the GPU failures is waived. All214 protected hashes and25 deployed module
hashes match. Original owned runtime, prior sparse DLL/F32 pins and retained
version4/CPU-control backups match their respective manifests. The readback GPU
Job, passing CPU replay Job and both failed single-op GPU Jobs retired, with all
exact PIDs absent. Four new setup censuses are complete, not failed-compute host
attribution. Final controller is idle/unloaded with no private listener; replaced
goal ID/objective/status/budget are unchanged. CPU fixture outputs are verified
absent. `readback-final-verification.json` records these checks append-only.

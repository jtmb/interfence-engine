# Dense rotation passes; sparse object limit remains - 2026-11-11

> Follow-up: [bounded sparse backing/page-offset binding](2026-11-11-sparse-backing-batches.md)
> completes a new dense/sparse rotation lifecycle with60 sparse-owned objects at
> peak. The original failed sparse run below stays failed; strict memory isolation,
> HTTP and full-model/live-savings/sustained-inference gates remain unqualified.

## Outcome

**The untraced scalar-attention candidate passes the complete dense rotation
lifecycle:**1,306,624 references at the unchanged0.002 tolerance,598,400 checked
packed bytes and204,176-byte canonical cache-state round-trip. Actual padded
spans256 /65024 /256 all execute successfully, including distant growth and
clear/restore. Maximum reported attention error is0.00156599283.

Sparse passes initial numeric/packed checks and both state-preserving refusal
checks, but **actual distant growth fails Vulkan `ErrorTooManyObjects`**. There
is no passing dense/sparse pair, material live-model savings, HTTP backpressure
qualification or sustained correct inference without ejections. Production,
settings, workloads and the replaced paused goal remain unchanged.

## Actual active-partition arithmetic

A separately compiled trace preserves the original scalar F16/MMQ/F32-score
shader expressions. It observes selected head8/query2/partition0 in a separate
128KiB buffer, using the existing unused sink descriptor only when sinks are
absent. Native checks refuse other geometry/paths, and diagnostic synchronization
orders the shared evidence writes. The eight descriptors/128-byte push ABI are
unchanged. Ordinary compiled attention SPIR-V remains byte-identical while
tracing is staged. Instrumentation is not assumed code-generation neutral.

Actual saved records include256 query components,14 visible-key scores and
probabilities,14x256 value/product/post-add accumulators, final numerator/sum/max
and, in the second trace, all eight reduction lanes and rescale factors.

The original trace establishes:

- Shared stored query quanta/scales and packed K reproduce **all14 actual scores
  exactly**, not just within a tolerance.
- All3,584 recorded narrowed PV products match the independent half product.
-58 post-add results differ from separate half multiply/add, but **all** match
  fused half multiply-add. This is an observed fusion result, not a bad oracle
  silently waived or a claim every F16 operation is incorrect.
- The first trace reproduces all82 earlier captures byte for byte, including the
  original failed final output0.16050532460212708 vs0.16253657639026642.

The first analyzer incorrectly assumed its selected column lane's reduced
numerator must equal the final store.92/256 components differ while L/M match;
that refusal and original analyzer are retained. Existing scalar code permits
all column lanes to store the same final output coordinate. More observation is
required before claiming a universal race/driver/shuffle cause.

The expanded trace captures all eight lanes. Their half-rescale/reduction results
then reconcile exactly with stored numerator bytes, but the added observations
**change code generation/output**:69/82 preceding captures remain identical;
13 output/partial captures change. Its first write passes with max0.00189508498,
then read-only execution refuses the explicitly unsupported diagnostic geometry.
This is **not a correction or lifecycle pass**. Both diagnostic results remain
failed, and the altered debug result is not promoted.

## Source-backed, untraced candidate

The scalar shader's score accumulator used existing `ACC_TYPE`, while its PV
accumulator/reduction scratch remained `FLOAT_TYPEV4` (F16 on this path). The
candidate now uses the **existing accumulation policy** consistently for:

- PV accumulator and reduction scratch.
- Probability/value conversion **before multiplication**, not narrowing the
  product before accumulation.
- Accumulator rescale, reduction and normalization.
- One column writer per output coordinate; one column/dimension writer for
  grouped-query L/M stores. Grouped-query output converts directly to unchanged
  output type instead of narrowing an F32 accumulator through the old F16 helper.

There is no new F32 override: the actual native builder already requests it.
Selecting an F16 accumulator still selects F16 aliases. Q8 cache types/stored
scales, query quantization, probability/value operand storage, context, inputs,
masks, placement and0.002 checks are unchanged. F64 is not introduced. The scalar
grouped-query store path compiles, but this metadata protocol's actual
`gqa_ratio=1` does **not** independently qualify grouped-query behavior.

The first build refuses an ambiguous GLSL clamp overload (F32 vector/F16 scalar
bounds). Failed source/log/receipt are preserved. A narrow correction explicitly
casts the unchanged65504 bounds to the existing accumulator type. No candidate
DLL or GPU trial was installed from that failed build.

The successful qualification manifest removes **all** trace/capture selectors;
the runner clears inherited diagnostic variables. No trace buffer/shader or
retained-output diagnostic is selected during the new native qualification.

## Complete dense result

| Native phase | Padded KV rows | Checks | Maximum absolute error |
| --- | ---: | ---: | ---: |
| Actual builder initial16-query write | 256 | 720,896 | 0.00155675411 |
| Read-only4-query check | 256 | 180,224 | 0.00147639215 |
| Actual builder distant1-query write | 65,024 | 45,056 | 0.00156599283 |
| Read-only4-query check | 65,024 | 180,224 | 0.00147639215 |
| Restored read-only4-query check | 256 | 180,224 | 0.00147639215 |

Exact packed checks total598,400 bytes. All three read-only output hashes are
14156469189436595368. Canonical state is204,176 bytes, hash
18017419518803767483, byte-identical after native clear/restore/re-save. All five
submitted request owners synchronize and retire. Both actual rotation directions,
native cache constructor/copy/get/apply and scheduler input transfers remain in
the tested path; no model weights or generation are involved.

This is an **unpaired dense metadata qualification**, not a broad model-quality,
TPS or live-memory claim. Create has +4,096 bytes observer-private movement; the
strict zero-observer measurement gate remains false.

## Sparse failure and resource consequence

Sparse initial native builder/read-only checks pass901,120 references and191,488
exact packed bytes with the same errors/output hash as dense. Backing after the
actual256-row padded reads is4,325,376 bytes, not the earlier stored-space
fixture's tiny32-row window. Pre-submit cancellation and injected128GiB
**additional** reserve refusal both preserve canonical state/backing; their
request owners synchronize/retire. These are not HTTP or in-flight abort tests.

The next admitted distant growth fails before its compute completes:

```text
STRATA_SPARSE_KV_REFUSED vk::Device::allocateMemory: ErrorTooManyObjects
ROTATION_CACHE_FIXTURE_FAILED Native rotated distant write failed
```

The sparse adapter currently calls `allocateMemory` **once for each new page**.
Its per-transaction page/byte bounds do not bound aggregate Vulkan allocation
objects across cache buffers and growth transactions. Actual65024-row prefix
coverage implies many more allocations than the earlier small fixtures. The
native error is allocation-object exhaustion, not a new RAM/commit emergency or
attention failure. The exact driver's effective object ceiling/count at failure
was not captured; do not invent that number or call every source limit4096 the
observed device limit.

The failed growth's unknown outcomes retain backing/poison the owner until exact
retirement, as designed. Do not retry it unchanged or claim request-wide atomic
backpressure from this failure. Next qualify bounded page-offset suballocation/
batched backing with explicit allocation-object admission while preserving zero-
on-first-bind, existing live pages, poison semantics and all resource guards.
Do not simply raise object/page limits, reduce padded reads/context/cache
precision, close workloads or route the refusal into the fatal HTTP compute path.

The pair analyzer still refuses both the observer-contaminated strict measurement
and the incomplete sparse lifecycle. No comparison is force-admitted by reporting
only the passing dense/initial sparse subsets.

## Evidence and remaining gates

Trace root: `D:\Codex\strata\model-setup\2026-11-11-attention-math-v1`.
Its two `attention-math-*-analysis.json` files persist actual arithmetic; the
first-lane refusal, expanded-trace perturbation, original source/DLLs and both
failed results remain immutable. `instrumentation-preservation.json` records
exactly which82 captures did/did not remain identical. A pure preflight hook
ambiguity was refused before native edits and is also retained.

Candidate root: `D:\Codex\strata\model-setup\2026-11-11-attention-value-v1`.

- Current isolated manifest **`build-receipt-v2.json`**; failed build1 receipt/
  shader/log are preserved separately.
- `rotation-value-dense-v2/result.json`: complete dense pass,14 censuses.
- `dense-rotation-qualification.json`: exact full dense contract and explicit
  unpaired/non-isolated limitations.
- `rotation-value-sparse-v2/result.json`: initial checks/refusals pass, actual
  distant growth **failed**, six completed censuses only.
- `pair-analysis-refusals.json`: strict measurement and incomplete sparse refusal.

After sparse allocation-object handling qualifies, close real state-preserving
HTTP pressure/abort ownership and whole hybrid/recurrent/MTP context gates before
any guarded live-model savings/sustained-inference treatment. Original ejection
witnesses, completed work and replaced goal remain untouched. No user-only blocker.

## Final verification

357 CPU tests pass, with one deliberate ownership skip (358 scheduled).
Repository checks pass179 Python syntax files /20 skills /22 PowerShell files.
All214 protected hashes and25 deployed modules match; prior diagnostic and failed
build source/DLLs, original model failures and both native outcomes are preserved.
The closeout helper's tuple-versus-JSON-list comparison exception is preserved;
lossless JSON-normalized reanalysis matches the original arithmetic exactly.

Both diagnostic Jobs, the passing dense Job and failed sparse Job positively
retired; their exact PIDs are absent.27 completed censuses across these runs are
not a paired memory-isolation pass. Final controller inspection is idle/unloaded,
with no private listener. The replaced goal ID/objective/status/budget is unchanged.
Four empty owned scratch directories were removed; reusable builds and unique
failure captures remain. Both new roots have append-only `final-verification.json`
receipts retaining all unresolved gates. No commit, push, publication, CI, model
load or production activation occurred.

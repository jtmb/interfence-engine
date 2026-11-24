# Attention I/O and existing split-result isolation - 2026-11-11

> Follow-up: [actual partition arithmetic and existing-policy PV correction](2026-11-11-native-attention-value-pass.md)
> now qualify the complete dense rotation lifecycle without tracing. Sparse passes
> initial numeric/refusal gates but fails distant growth on allocation objects;
> paired/live-model and HTTP acceptance remain open.

## Result

The failing query/head's error is now observed **before inverse-V rotation and
already in the existing split-K results**. Actual query, mask and cache inputs
are verified; neither the final split reduction nor inverse rotation introduces
the material discrepancy. Both new diagnostic runs reproduce the original
**0.0020312517881393433 error against the unchanged0.002 limit**, and remain
failed. This is first-divergence evidence, not a qualified correction or an
ejection-prevention result.

No sparse rotation, full-model, HTTP or production activation occurred. The
state-preserving request-pressure boundary, complete hybrid/recurrent/MTP context,
material live savings and sustained correct inference remain unqualified. No
user decision, credential or manual step is needed to continue the diagnosis.

## Native observation, without another attention implementation

The first diagnostic retains the **existing** first `FLASH_ATTN_EXT` graph node
and its query/mask inputs, then reads them after scheduler synchronization. It
adds no attention graph and changes no operator, shader, input, native precision
policy, layout or numeric gate. Saved metadata records actual type/extents/strides;
the independent reader uses those strides instead of assuming contiguous queries.
Retaining outputs can alter allocation/fusion, so nonperturbation is checked
against the prior failed captures, not assumed.

Observed first attention I/O:

| Tensor | Type /dimensions | Byte strides | Bytes |
| --- | --- | --- | ---: |
| Rotated query | F32 /256,16,16,1 | 4,16384,1024,262144 | 262,144 |
| Mask | F16 /256,16,1,1 | 2,512,8192,8192 | 8,192 |
| Flash output before inverse-V | F32 /256,16,16,1 | 4,1024,16384,262144 | 262,144 |

All65,536 query floats match the independent Hadamard transform exactly; all4,096
mask values match the declared visible rows/padding. The earlier191,488 initial
packed cache bytes remain exact. All78 preceding prequant/cache/reference/final-
output captures are **byte-identical** to the earlier failed diagnostic.

Existing native dispatch diagnostics identify the scalar
`flash_attn_f32_f16_aligned` pipeline, backed by compiled
`flash_attn_f32_f16_int8.spv`. Its captured runtime module matches that exact
compiled module plus the already-existing FP16 controls. Specialization is:

```text
256,8,32,256,256,0,8,4,64,0,2,0,8,8,34,34
```

All11 layer dispatches use the same pipeline and128-byte push layout, dispatch
groups8,16,1, four split-K partitions and64-row partition span. The diagnostic's
wide-shuffle override is explicitly absent. Quantizer tracing stays disabled;
this stage changes neither the corrected Q8 shader nor flash-attention shaders.
The existing native F32 score-accumulation policy is preserved.

## Failing query2 /head8 /component129

For this head,14 keys are visible. Independent saved-data reference scores and
softmax weights are persisted, but these are **CPU references**, not observed
internal GPU scores or probabilities.

| Observation | Value |
| --- | ---: |
| Selected flash output's maximum error before inverse-V | 0.004332900047302246 |
| Independent inverse-V of captured flash output vs actual final output, max | 0.00000011920928955078125 |
| Actual final component129 | 0.16050532460212708 |
| Independent reference component129 | 0.16253657639026642 |
| Original final absolute error | 0.0020312517881393433 |
| Original acceptance limit | 0.002 |

The inverse-V reconstruction reproduces the failing component exactly. Its tiny
whole-vector rounding difference is separate from the unchanged original
attention accuracy limit; it is not a relaxed numeric acceptance criterion.

## Existing native split-buffer readback

A separately declared second diagnostic adds a capability-discovered, fixture-only
read of the **existing** `prealloc_split_k` after the complete graph synchronizes.
It neither allocates nor writes that buffer. Querying its exact extent precedes
the bounded read; both calls require fixture/capture flags and a maximum4MiB
extent. The shader source, compiled shader bytes, specialization, inputs and
every original gate remain unchanged.

The1,056,768-byte buffer holds the last same-input layer dispatch's existing
split numerators and softmax sum/max statistics. This is **not** a live snapshot
of the first layer. All11 layers have the same verified inputs/final outputs, and
normalizing the observed last-layer partials reconstructs the first captured
flash output within1.1920928955078125e-7.

Selected head/query's observed partitions:

| Partition | Softmax sum | Softmax max | Nonzero numerator components |
| --- | ---: | ---: | ---: |
| 0 | 1.4996848106384277 | 2.2263071537017822 | 256 |
| 1 | 0 | -1.7014117331926443e38 | 0 |
| 2 | 0 | -1.7014117331926443e38 | 0 |
| 3 | 0 | -1.7014117331926443e38 | 0 |

Only partition0 covers the14 visible keys. Dividing its observed numerator by
its observed sum already yields the materially wrong attention vector; empty
partitions contribute nothing. The final split reduction and inverse rotation
are therefore not sole sources of this discrepancy.

Every captured active numerator component lies exactly on the F16 grid. Inspected
scalar shader source uses `FLOAT_TYPEV4 Of`, F16 probability/value operations and
F16 reduction scratch even when score accumulation uses F32. This is a concrete
lead, **not proof those operations are the sole cause**: internal query
quantization, per-key scores/probabilities and individual PV contributions have
not yet been captured. Do not blindly widen all arithmetic, change the native
precision policy, alter inputs or raise tolerance to declare a pass.

## Evidence and next step

Private root: `D:\Codex\strata\model-setup\2026-11-11-attention-io-v1`.

- `declaration.json`, `build-receipt.json`, `attention-io-dense-v1/result.json`:
  original-node I/O diagnostic; remains **failed**.
- `partial-v2-declaration.json`, current isolated manifest
  **`build-receipt-partial-v2.json`**, `attention-partial-dense-v2/result.json`:
  existing split readback; also **failed**.
- `attention-{io-dense-v1,partial-dense-v2}-analysis.json`: complete query/mask,
  previous-capture equality, selected shader and first-divergence reconciliation.
- `before-*`, `before-partial-*`: predecessor and first-diagnostic source/DLLs
  retained. Earlier failed receipts and runtime pins are not rewritten.

Next observe the active partition's internal query-block scales/quanta, per-key
scores/probabilities and weighted-value reductions at the same query/head. Keep
the source F32 policy, Q8 cache/context/placement, inputs/masks and0.002 gate.
Then qualify any source-backed arithmetic correction without diagnostics before
spending sparse or full-model tests. Safe request-scoped HTTP pressure/abort
handling remains a separate mandatory gate; never send sparse refusal into the
existing prompt-clearing compute-error path as if it were safe backpressure.

## Final verification

**352 CPU tests pass, one deliberate ownership skip (353 scheduled)**; repository
checks pass173 Python syntax files /20 skills /22 PowerShell files. All214
protected hashes and25 deployed modules match. Predecessor and first-diagnostic
DLL/source backups, every original failure and both new failed results remain
preserved. Current native changes are only the declared gated I/O/existing-buffer
observation hooks; attention and quantizer shader math/compiled attention bytes
remain unchanged.

Both failed Jobs positively retired and their exact PIDs are absent. Six completed
setup censuses are not failed-compute memory attribution. Final controller is
idle/unloaded with no private listener; replaced goal ID/objective/status/budget
and original model-failure report remain unchanged. CPU scratch is verified
absent; two empty owned scratch directories were removed. Reusable source/build/
SDK and unique tensor/shader/partial evidence remain for the next diagnostic.

Append-only `final-verification.json` records the source, ownership and still-
failed rotation/request/model gates. No commit, push, publication, CI, model load
or production activation occurred. Ejection prevention remains unresolved.

# Attention corrections and bounded sparse Q8 lifecycle — 2026-11-11

> Follow-up: [the real llama cache class now passes bounded allocation/access/
> canonical state-I/O tests](2026-11-11-llama-cache-adapter.md). Full scheduler,
> larger/rotated/recurrent/MTP model caches and live ejection prevention are still
> unqualified. Earlier artifacts below remain immutable, not current DLL pins.

## Outcome and boundary

**The previously failing synthetic GPU attention now passes**, and a dense/sparse
Q8 pair completes indexed writes, gather, padded attention, disjoint growth,
zeroing, clear, packed-row save/restore and read-only recomputation. Both retain
256MiB capacity. Sparse backing is384KiB initially and512KiB after growth, with
matching dense outputs and packed state. The pair's9,216 captured attention
references pass the original0.002 absolute tolerance.

This closes the encountered bounded Q8 correctness/lifecycle gate, **not the
overall model-ejection problem**. No high-level llama cache allocator or scheduler
uses this adapter. Full llama state I/O, copy, cancellation, pressure recovery,
live-model resource savings and sustained correct guarded inference remain open.
No model, controller, profile, credential, workload or replaced-goal action occurred.
Ordinary routing remains the25-file `recovery-accounting-2026-11-10` deployment.

## Two independent source-backed corrections

### 1. Respect the subgroup size the backend can actually enforce

The small-row AMD tuning branch selected subgroup32 without checking whether
compute pipelines could require that size. A fresh capability query reports
native subgroup64 and `requiredSubgroupSizeStages: None`. Actual pipeline traces
request no required size while specializing the shader's subgroup constant to32.
The128-thread shader consequently expected four subgroups where native64 yields
two, including shared reduction layouts.

`attention_subgroup_policy.hpp` preserves a preferred size only when actual
compute subgroup control supports it; otherwise it selects native size. Pure
native policy assertions pass. Saved traces show that **only specialization ID8
changes32→64**: shader bytes/ABI, push constants, descriptors, geometry, captured
inputs, precision/default accumulation and flags are unchanged. Materialized F32
then passes512 references, but both Q8 paths still fail320/512 each.

The proposed AMD wide-shuffle diagnostic was **not run**. Its flag8 remains off;
the observed mask flags stay2. This is not evidence for a new shuffle workaround.

### 2. Scale the integer dot before narrowing its contribution

The MMQ shader contained:

```glsl
Sf[r][c] += ACC_TYPE(acc) * ACC_TYPE(Qf[qib].ds.x) * k_dm.x;
```

With the original F16 accumulator variant, this converts the **unscaled int32
dot sum** to F16 before multiplying dequantization scales. The independent saved-
input arithmetic audit checks864 partial dots and finds nine overflowing raw
conversions in four query/head groups. For example, batch1/head1/key row2/
components24–31 sum to71,181, above F16 maximum65,504. The stored scales yield a
finite F32 contribution0.119724207, representable as F16 value0.119750977.

The isolated candidate changes only that expression:

```glsl
Sf[r][c] += ACC_TYPE(float(acc) * float(Qf[qib].ds.x) * float(k_dm.x));
```

The scaled contribution still narrows into the **same ACC_TYPE**; no F32
accumulator override, model/cache dtype change or precision-policy switch occurs.
This deliberately fixes intermediate conversion order, rather than changing the
test input/shape, skipping a path or loosening tolerance. The offline witness
covers four groups while five output groups failed: it is not a complete trace of
the shader's internal failure propagation. The native before/after test, below,
provides the actual correctness result for these inputs.

The audit's first Windows Python half-encoder attempt raised `struct.error` on an
integer overflow before any native mutation. Converting that integer to float
first yields the intended overflow witness; the parser exception and correction
are separately retained. Neither changes the0.002 numeric acceptance gate.

## Same captured inputs, unchanged precision and oracle

All replays use the existing standalone executable and literal GPU readbacks:
width64,32 K/V tokens, four queries, two query heads/one KV head, F16 mask with
12–15 valid rows and default accumulation. Single-attention graphs contain no
cache writes/gathers. Inputs remain byte-identical before and after compute.

| Candidate | Padded Q8 failures /512 | Materialized Q8 failures /512 | Materialized F32 failures /512 |
| --- | ---: | ---: | ---: |
| Traced baseline, subgroup32 | 507 | 503 | 507 |
| Capability-correct subgroup64 | 320 | 320 | 0 |
| Subgroup64 + scale-before-narrow | **0** | **0** | **0** |

Final maximum errors are0.0009765625 for both Q8 paths and0.001953125 for F32,
below0.002. SPIR-V ABI remains specialization IDs0–15, bindings0–7 and32 four-byte
push members. MMQ correction leaves specialization/push/descriptor/geometry
unchanged; only MMQ shader arithmetic changes. Exit0, Job retired, no guard abort.
This is native synthetic validation, not broad model/shape or driver qualification.

## Bounded dense/sparse Q8 lifecycle

The existing version5 fixture executable is unchanged. A new manifest pins the
corrected DLL rather than rewriting any old failed manifest. Each adapter runs:

1. Create256MiB cache; sparse empty clear allocates no backing.
2. Prepare disjoint rows and padded attention spans; verify new bytes are zero.
3. Indexed I64 writes, I32 gather, packed Q8 byte agreement and attention.
4. Prepare a distant additional row without moving the virtual address or
   changing previous bytes; run the same computations again.
5. Save2,584 packed K/V bytes, clear all eight covered64KiB pages, restore exactly
   those bytes without growing backing, and recompute **without cache writes**.
6. Require pre-clear/read-only restored output hashes to match; release and
   positively retire the exact owned Job.

Both pass ten invalid range/index refusals without backing mutation. Dense and
sparse packed/output hashes and all lifecycle counters match at every phase.
Independent capture analysis checks132 input snapshots and **9,216 attention
scalars** across three paths × three stages × two adapters. These include the
materialized controls, not just the fixture's primary padded-output counter.
All three restored attention hashes match their pre-clear hashes.26 phase
censuses are complete with no unknown allocation charges.

This is packed-row serialization inside a synthetic executable, **not** llama's
complete state-file format or proof of cache copy/cancellation/pressure behavior.
The adapter remains single-stream, explicit and fixture-gated, with256MiB bound;
computed indices/multiple streams and unsupported I/O routes remain refused.

## Measured capacity and host charges

| Quantity | Dense | Sparse |
| --- | ---: | ---: |
| Logical capacity | 268,435,456 bytes | 268,435,456 bytes |
| Initial backing | 268,435,456 bytes | 393,216 bytes |
| Backing after distant growth | 268,435,456 bytes | 524,288 bytes |
| Create + preparation system-commit delta | 274,944,000 bytes | 5,386,240 bytes |
| Create + preparation process-private delta | 272,502,784 bytes | 5,373,952 bytes |

Exact unused backing initially avoided is268,042,240 bytes. The paired
system-commit delta difference is269,557,760 bytes; private difference267,128,832.
These are **one normal-workload synthetic pair**, not exact attribution of every
global byte or a live-model reduction. Do not add private/GPU/system counters as
independent charges or sum repeated lifecycle deltas. Observer-private changes
are zero; host commit limit remains54,607,749,120 bytes at every paired endpoint.

Both buffers stay device-local on the same GPU. Sparse backing is non-host-visible
with native transfer I/O, unlike the dense mapped allocation; no fictitious
contiguous mapping is claimed. Full occupied capacity ultimately requires full
backing. Model weights are unaffected; nothing guarantees a full-context model
fits under every workload. Guards,200MB emergencies, workloads and pagefile remain.

## Provenance and next gate

Private analysis/build root:
`D:\Codex\strata\model-setup\2026-11-11-attention-dispatch-v1`.

- Baseline/fixed subgroup traces: `trace-baseline-v1`, `trace-subgroup-fixed-v1`.
  `subgroup-dispatch-comparison.json` pins the unchanged ABI/geometry evidence.
- Current isolated DLL: `mmq-scale-build.json`; passing replay manifest:
  `single-op-mmq-scale-manifest.json`, result `trace-mmq-scaled-v1/result.json`.
- `mmq-narrowing-arithmetic-witness.json`, `mmq-scale-dispatch-analysis.json`,
  `Q8-lifecycle-comparison.json` preserve the read-only analyses.
- `before-ggml-vulkan.dll` is pre-trace; `before-subgroup-fix-ggml-vulkan.dll` is
  traced failing baseline; `before-mmq-scale-ggml-vulkan.dll` is the subgroup-
  corrected Q8 failure. Their old manifests are immutable, not current DLL pins.

Lifecycle results/captures remain under the existing Q8 root:
`...\2026-11-11-sparse-kv-q8-v1\q8-dense-mmq-scale-v1` and
`q8-sparse-mmq-scale-v1`. Its current pair manifest is `q8-build-mmq-scale.json`;
`q8-build-v5.json` and all earlier failures remain unchanged.

Next implement and qualify an explicit, capability-discovered high-level cache
allocation/access adapter, including per-layer/stream/cell coverage, llama state
I/O and synchronized admission/cancellation/pressure behavior. The native source
still uses ordinary cache allocation and clear/state entry points in
`src/llama-kv-cache.cpp`; merely replacing its allocator would not satisfy these
contracts. No model is routed to sparse buffers yet. Material live-model savings
must be demonstrated before sustained guarded-inference acceptance. Preserve the
replaced paused goal; do not resume it or replay completed project writes.

## Final verification

Current source: **318 CPU tests pass,one deliberate ownership skip (319
scheduled)**; repository152 Python syntax files /20 skills /22 PowerShell files
pass. Pure native subgroup-policy assertions and native GPU numeric validation
are separate from that suite. All214 protected hashes and25 deployed module
hashes match, including the original failed model report. Original owned native
runtime and each pre-trace/pre-subgroup/pre-MMQ rollback DLL/source are pinned;
all earlier failed build/parser/GPU receipts remain failed and unchanged.

All five traced/pair Jobs are retired with exact PIDs absent: two failed baselines,
one passing single-op replay and both passing lifecycle adapters. Final controller
is idle/unloaded, no private backend listener exists, and replaced goal ID,
objective hash, status and budget are unchanged. Test scratch is verified absent;
reusable declared native builds and unique failure evidence remain for integration.
`final-verification.json` records these checks append-only. No commit, push,
publication, CI, production activation or live-model acceptance occurred.

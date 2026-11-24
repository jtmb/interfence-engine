# Server request ownership and production checkpoint costs - 2026-11-11

## Result

Actual CPU-native server code now runs a real decode, MTP catch-up, sampling,
partial/final result publication and the real queue yield worker with seeded
request slots. The probe qualifies **request ownership around cancellation**, and
it **refuses server rollback**: `server_recovery_qualified` is false and no retry
was installed or executed.

Separately, the existing post-submit abort path was observed to enter its legacy
smaller-batch retry boundary. That path remains unsafe and unmodified. The new
evidence makes the refusal explicit rather than assumed.

**No production route, status handling, profile, guard, context or model was
changed.** Production remains `recovery-accounting-2026-11-10`; the learned model
was not loaded and no GPU module was initialized.

## What the server probe demonstrates

| Observed | Result |
| --- | --- |
| Exact server CPU logit comparisons against native control | 128 |
| Initial actual partial responses | 2 |
| Successful microbatches during concurrent cancel | 2 |
| Yield-worker deferrals of the mutating cancel | 2 |
| Late output delivered to the cancelled reader | 0 (refused) |
| Peer sampler/generated-token state changed by cancel | No |
| Stale cancel against a reused slot | Refused |
| Delayed result crossing a reused slot/request boundary | Refused |
| Peer final result delivered | Exactly once |
| Request owner releases / real queue thread retirement | 3 / retired |
| Partial abort2: successful microbatch / native abort | 1 / 2 |
| Partial abort memory | Target mutated, draft preserved, no publication |
| Legacy abort2 smaller-batch retry boundary | Observed at n_batch 4, **not executed** |

The concurrent cancellation is **not** an in-flight abort. Both real microbatches
completed before the queued cancellation retired the slot; the worker declined to
mutate a live slot while decode was running. That is correct ownership and
publication behavior, not state-preserving interruption.

The partial-abort case is the unsafe boundary: the target's first microbatch
succeeds, the next aborts with native2, and the existing server code proceeds
toward a smaller-batch KV retry with no group rollback. The probe stops there and
cancels the seeded owners. It does not claim the retry is safe.

Scope is synthetic: seeded slots/tasks, the existing fixture model (no learned
weights), two sequences, context256, microbatch4, CPU sampling. HTTP tokenization,
real client/SSE delivery, GPU server execution, true multi-slot contention and
model quality are **not** qualified.

## Production checkpoint cost refusal

The existing explicit GPU transport admits at most **16 MiB per tensor** and
**64 MiB visible group payload**. The hash-pinned historical real-run geometry is
Q8_0 KV rows of 544 bytes over 131072 cells: **68 MiB per KV tensor**, with
target10 + draft1 attention layers.

A full-capacity KV capture plus one verification copy would move
**3,137,339,392 bytes** before recurrent state, outputs, samplers, metadata,
allocator and driver costs. That exceeds both caps by orders of magnitude. The
reported recurrent state is 251.25 MiB.

Therefore:

- Full-capacity snapshots are **not admitted** for production geometry.
- The caps and the 131072 context were **not** raised or reduced to force a fit.
- Copying full KV capacity after an emergency would add substantial memory and
  host traffic; it would not be a memory saving.
- The next workable direction is occupied-range capture with explicit capability
  and complete logical-state semantics, or pre-submit pressure deferral that
  avoids checkpoints entirely.

This audit is arithmetic from saved metadata, **not** a live-model region census
and not a measured allocation.

## Preserved failures and corrections

Private root: `D:\Codex\strata\model-setup\2026-11-11-server-recovery-owners-v1`.

- `native-result.json`: seeded generating slots lacked prompt-start stats; native
  `GGML_ASSERT(t_start > 0)` aborted after real graph work.
- `native-v2-result.json`: the partial completion result has no clone override;
  the base clone aborts "not implemented".
- `native-v3-result.json`: real release detokenizes slot tokens; the synthetic
  vocabulary had no initialized tokenizer.
- `build-receipt-v4.json`: an invalid appended CMake function call failed
  configure; no compile or native run occurred.

Each correction uses existing public/native APIs and preserves every earlier
executable, source, log and receipt. No assertion, ownership check or publication
gate was relaxed.

## Next gate

Implement an explicit server abort contract only when it can preserve request
identity, slot/cache state, samplers and unpublished output as one transaction.
Until then, prefer preventing pressure from becoming a compute abort: pre-submit
deferral already exists and is the safer live path.

After that, a changed live-model memory treatment must show material savings,
then sustained correct inference with the unchanged 200 MB emergencies and
emergency retirement. Ejection prevention remains unproven.

## Evidence

- Native success: `build-receipt-v5.json`, `native-v4-result.json` exit0, empty Job.
- Cost refusal: `production-checkpoint-cost-refusal.json`.
- Saved-result mutation refusals: `independent-evidence-verification.json`.
- Final CPU suite: 419 passed / one deliberate ownership skip (420 scheduled).
- Repository checks: 212 Python / 20 skills / 22 PowerShell.

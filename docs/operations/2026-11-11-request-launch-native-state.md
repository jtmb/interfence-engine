# Launch admission and native state-owner checks - 2026-11-11

> Follow-up: [sampler-view ownership and actual MTP/slot control methods](2026-11-11-sampler-MTP-slot-owners.md)
> reproduce/fix clone alias and sliced-view loss, and test actual MTP `accept()`
> and server cancellation with seeded slots/vocab-only contexts. Actual partial
> computation, complete MTP checkpointing and live-model acceptance remain open.

## Result

The isolated, opt-in native task path now checks pressure **before CLI
tokenization, slot selection, request launch and idle-cache mutation**. Deferred
requests recover even when no slot is active. Cancellation also cleans queued
owners at dispatch, closing the cancel-post/pop/defer race.

The actual native queue/response reader and authenticated loopback HTTP fixture
pass with **real bounded CPU cache/recurrent/draft/sampler owners**. Request
launch/decode remains a simulated adapter; this does not execute the actual
`server_slot` or loaded `llama_context` path. Production and guards are unchanged.

## Source changes

`scripts/runtime/build_request_launch_native.py` applies incremental, exact-anchor
transforms to the preceding pressure-stage source. It must not be replaced by
rerunning the earlier builder over its backups.

- Launch admission uses the existing opt-in selector and RAM/commit policy. A
  refused task moves intact into the native deferred queue, before `task.cli`,
  `get_available_slot()`, `launch_slot_with_task()` or cache-idle operations.
- The pre-prepare check now considers deferred requests as well as active slots.
  The existing interruptible50ms wait continues while pressure persists. Healthy
  recovery offers one deferred request again; if no slot is active, it returns
  without entering idle/preparation work first.
- Cancellation cleans the matching task ID again under the queue lock when the
  cancel task is dispatched. A request popped before cancellation was posted can
  otherwise defer after the first cleanup and remain orphaned. No task-ID
  tombstones, slot-number-only release or broad peer cancellation are introduced.

This is **native task-launch admission**, not admission before all HTTP work.
The HTTP thread's existing tokenization precedes task enqueueing and is not yet
covered. Nor is this a reservation guaranteeing future allocations. Existing
2GiB pause/256MiB hysteresis and invalid-telemetry refusal remain unchanged; the
200MB emergency/hardware/ownership guards are not weakened.

## Actual native owner evidence

`scripts/checks/request_native_state_fixture.hpp` constructs bounded native
classes in a separate CPU/static build against the same source:

- Real `llama_memory_hybrid`, with Q8 attention storage and F32 recurrent buffers.
- Native sequence/cell metadata, including `head`, `used`, `src`, `src0`, tails,
  memberships, rollback indices and all recurrent tensor bytes/snapshot groups.
- A separate native Q8 draft cache, not an actual running MTP driver.
- Two native sampler chains with penalties/history and RNG. Cloned samplers'
  64-token continuations use fixed synthetic logits to detect changed state; they
  are not model-generated answers or a sampler serialization contract.

The metadata-only model explicitly refuses all weight loading and inference
graphs. Cache tensors contain bounded fixture data; no real model is loaded.
Full original context/geometry, GPU sparse backing, common/backend MTP samplers
and loaded-model correctness are not qualified by this small CPU fixture.

The final test observes **11,588 bytes** of native state/metadata/continuation
evidence, with **59 exact comparisons** through pressure and cancellation. It
also directly calls native sequence operations after the queue test:

1. Unsupported hybrid recurrent partial rollback returns false and preserves the
   complete snapshot exactly. This is a specific `seq_rm` refusal, **not** proof
   that a native decode allocation failure is side-effect-free.
2. Removing sequence0 from hybrid and draft memory and retiring its sampler leaves
   sequence1's canonical hybrid/draft state, positions and sampler continuation
   identical. This is native component ownership, not actual server-slot abort.

## Queue/HTTP test outcome

The fixture verifies low RAM, low commit, invalid telemetry and recovery
hysteresis leave tokenization/selection/launch/idle-cache counters at zero. HTTP
metrics remain responsive; unauthenticated requests are refused. Deferred reader
cancellation removes only its exact ID, and stale cancellations cannot affect a
reused slot's new owner. Recovery needs no new incoming task when all slots are
idle. The deterministic cancel-post/pop/defer interleaving leaves no ghost task.

```json
{
  "state": "passed_native_state_launch_boundary_not_model_inference",
  "deferred_idle_recovery_without_new_task": true,
  "cancel_deferred_exact_ID": true,
  "cancel_post_pop_defer_race": true,
  "stale_cancel_preserves_reused_owner": true,
  "launches": 3,
  "submissions": 2,
  "remaining_active_owners": 0,
  "remaining_deferred_requests": 0,
  "native_partial_rollback_refused_without_mutation": true,
  "native_sequence_retirement_preserves_peer": true,
  "MTP_carryover_qualified": false,
  "real_model_inference": false,
  "post_submission_abort_qualified": false
}
```

Three admitted simulated launches comprise one cancelled live request and two
once-only completions. Actual native owner bytes remain checked independently of
those adapter counters. The test exits0, positively retires its exact Job and has
no remaining fixture listeners or loaded inference/GPU DLLs.

## MTP and post-submission limits

The preserved source audit confirms actual MTP has mutable pending/verification/
chain hidden state, batch indices and common/backend sampler owners, but no
`get_state`/`set_state` overrides. The inherited getter returns false and setter
does nothing. A separate draft-cache test must not be called MTP checkpointing.
No rollback/retry path was enabled on this incomplete contract.

Actual post-submission `-2`/abort2 handling remains unsafe/unqualified. Earlier
microbatches may already have mutated state; the original prompt-clearing error
path and abort2 TODO remain visible. Strict memory isolation from the preceding
GPU rotation pair still fails. Material live-model savings and sustained correct
ejection-free inference remain unproven.

Next qualify actual `server_slot`/`llama_context` partial-processing ownership,
complete MTP carryover/sampler capability and HTTP-thread admission before guarded
whole-model testing. No user-only manual step or decision blocks this work.

## Evidence and preservation

Private root: `D:\Codex\strata\model-setup\2026-11-11-request-launch-v1`.
Current CPU/native-state manifest: **`build-receipt-v3.json`**.

- `declaration.json`, `before-*`: stage ownership, original server/queue/CMake
  source and preceding passing executable/state fixture retained.
- Build1's penalties-API compile refusal is retained, including failed header/log/
  receipt. Build2 adds the native API's required vocabulary count16, keeping all
  fixture penalties/history/seeds unchanged. Build3 extends only the fixture with
  native sequence refusal/retirement checks; both passing outcomes remain saved.
- `native-launch-retirement-result.json`: current exact native outcome and Job/
  module/listener evidence; `native-launch-result.json` preserves the initial pass.
- `post-submit-MTP-refusal.json`: unsafe compute path and missing MTP checkpoint
  contract. Its initial cp1252 reader refusal is recorded; explicit UTF-8 reading
  corrects the reader without changing/ignoring source bytes.

The preceding pressure-stage manifest's server/queue/CMake pins are historical;
their exact original bytes remain in this stage's `before-*`. The new manifest
pins current source. All deployed inference DLLs and production modules stay
unchanged. The CPU static build exists to access internal native owners without
replacing those DLLs; reusable components remain available for the next stage.

## Final verification

371 CPU tests pass, one deliberate ownership skip (372 scheduled); repository
checks pass186 Python syntax files /20 skills /22 PowerShell files. All214
protected hashes and25 deployed modules match. Exact transforms/current source
pins and the preserved earlier source/executable pins reconcile.

Both CPU fixture Jobs positively retired, exact PIDs are absent, and their HTTP
listeners/inference or GPU DLLs were absent at the observed endpoint. Final
controller inspection is idle/unloaded, with no private listener; the replaced
goal and original model-failure report are unchanged. Two empty owned scratch
directories were removed; the CPU static build and unique evidence are retained.

`final-verification.json` separates the passing task-launch/native-component gates
from unqualified actual server-slot/context/MTP/post-submit recovery, strict memory
isolation, live-model savings and sustained ejection prevention. No production
activation, model load, service restart, commit, push, publication or CI occurred.

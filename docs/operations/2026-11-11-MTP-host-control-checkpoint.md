# MTP host-control checkpoint - 2026-11-11

> Follow-up: [actual CPU partial-context/group recovery](2026-11-11-CPU-partial-context-recovery.md)
> now restores target/draft CPU context and wrapper/caller owners on a synthetic
> success-then-abort graph. GPU/trained-model/MTP process/draft recovery remains
> unqualified; this host-control-only report and its original failures remain intact.

## Result and scope

An explicit, one-shot **host-control** snapshot now restores the actual MTP
driver's hidden rows, indices, configuration, counters and CPU sampler owners.
Borrowed batch embeddings/state and placement-pattern strings are deep-owned;
restored data survives snapshot destruction. The isolated native fixture passes.

**This is not full MTP/request rollback or an ejection fix.** Production is
unchanged. No target/draft context memory, output buffers, scheduler/device state,
speculative wrapper or caller-owned result is restored; no decode retry is wired.

## Ownership and refusal contract

`scripts/runtime/patches/native_mtp_control_checkpoint.hpp` captures the actual
driver, not a replacement metadata model. It stages all copies before publishing
a new identity; restore commits through non-throwing swaps on the serialized owner
thread after synchronizing the same target/draft contexts.

- Capture covers pending/verification/chain rows, verification counts, batch
  indices, sampler configurations, draft configuration, call/token/accept counters
  and timing counters. CPU sampler clone/copy preserves active candidate views,
  RNG, history and reasoning-budget state.
- Snapshot identity, request lease, driver address, context pointers and geometry
  must match. `begin()` or a newer capture invalidates the older snapshot; restore
  is single-use. This is a caller-owned serialized-thread contract, not a general
  concurrent API or automatic proof of external request ownership.
- Active backend chains, backend common samplers, unqualified active grammar and
  unsupported clone capabilities refuse explicitly. No settings are changed to
  obtain support. Context/backend handles remain borrowed from their existing
  owners; device state is not copied.
- Both `common_batch` borrowed inputs and the rendered `llama_batch_ext` are
  deep-copied. Backing transfers to the real driver on restore, including borrowed
  placement-pattern strings; placement values/handles are not changed.
- Visible payload is limited to64MiB, sequences64, hidden width65536, batch4096
  tokens and sampler traversal16 levels/128 nodes. The final bounded fixture tracks
  **23,412 visible bytes**. This is **not an exact allocation/commitment bound**:
  opaque sampler/configuration allocations, allocator overhead and other runtime
  costs remain unmeasured. Snapshots allocate memory and need real resource
  admission before any future live integration; they are not memory savings.

## Observed cleanup failure and correction

The first native run passed MTP control restoration but failed injected sampler
clone cleanup. Its diagnostic retained `refused=1 before=1 after=2`: one cloned
owner remained despite staged RAII. Both runs retain failed/exit1 results.

MSVC's existing `/EHsc` assumes `extern "C"` calls do not throw. The native clone
API calls a throwing clone callback through that boundary. With **only** the
target-scoped `/EHc-` correction, the byte-identical diagnostic fixture passes
both common-subowner and nested-chain injected cleanup cases. This qualifies the
tested unwind behavior, not every allocation failure or a cause of the reported
model ejections. RAII remains required for root and staged child ownership.

The correction affects only the owned `llama`/`llama-common` build targets. No
global compiler/SDK setting, model setting, driver or deployed DLL changed.

## Native evidence

The actual MTP/common-sampler/native-batch fixture uses real **vocab-only**
target/draft contexts: no scheduler, cache, weights, process/draft or decode.
Seeded hidden rows are fixture inputs, not model-generated activations.

```json
{
  "state": "passed_MTP_host_control_checkpoint_not_context_recovery",
  "native_sampler_continuations": 128,
  "partial_clone_cleanup_cases": 2,
  "two_sequence_restored_sampler_steps": 64,
  "borrowed_and_rendered_batch_deep_owned": true,
  "borrowed_configuration_pattern_deep_owned": true,
  "foreign_or_wrong_lease_refusals": 2,
  "context_and_geometry_refusals": 2,
  "invalid_batch_extent_refusals": 2,
  "new_capture_invalidates_previous": true,
  "begin_invalidates_stale_checkpoint": true,
  "consumed_checkpoint_replay_refused": true,
  "active_backend_restore_refused": true,
  "target_draft_context_memory_restored": false,
  "actual_partial_decode_recovered": false,
  "runtime_retry_installed": false
}
```

Grammar/backend/unclonable/budget refusals also pass. The overflow and rendered-
batch refusals preserve the existing identity; wrong-owner/context/geometry
refusals leave the tested driver rows unchanged. Numeric/byte assertions were not
relaxed, and both original failed results remain preserved.

Private root: `D:\Codex\strata\model-setup\2026-11-11-mtp-control-checkpoint-v1`.
Current manifest **`build-receipt-v3.json`** and result
**`native-control-v3-result.json`** pin the expanded qualification. Original
`build-receipt.json`/`native-control-result.json`, diagnostic receipt/result and
the unchanged-fixture exception-policy pass remain separate, with source backups
and distinct executable hashes. The single previous CPU/static build is reused.

## Remaining recovery boundary

`context-wrapper-recovery-refusal.json` pins the unchanged unsafe decode/server
status path and the missing owners. Native disk context state currently stores
model architecture plus the memory module, not logits/nextn/layer outputs,
sampling outputs, output mappings, batch allocator or scheduler/graph state.
Wrapper `dparams`/`impl_last`/`synth_probs` and caller-owned result/probability
views also remain outside this driver snapshot. The inherited MTP disk checkpoint
getter still reports unsupported; it was not replaced with a partial success.

Next implement/qualify synchronized target/draft context and wrapper/result
ownership across **actual successful then failed partial processing**, before
connecting any retry. Arbitrary native `-2`/abort2 outcomes remain unsafe to retry.
HTTP-thread tokenization admission, failed strict memory isolation, material
live-model savings and sustained correct guarded ejection-free inference stay
open. No user-only credential, decision or manual action blocks engineering work.

## Final verification

383 CPU tests pass, one deliberate ownership skip (384 scheduled). Repository
checks pass192 Python syntax files /20 skills /22 PowerShell files. All214
protected hashes and25 deployed modules match, with inference DLLs unchanged.
Original declaration/failed/diagnostic/passing source and executable pins are
explicitly reconciled; no historical manifest was rewritten.

All four native Jobs positively retired and exact PIDs are absent. Both original
failed results keep exit1; the two passing results keep exit0. No fixture listener
or inference/GPU DLL was loaded at the observed endpoints. Final authenticated
controller state is idle/unloaded with no private listener; the replaced paused
goal and original real-model failure report are unchanged. Two empty owned scratch
directories were removed; reusable components and unique evidence are retained.

`final-verification.json` keeps actual context/wrapper/device recovery, HTTP-thread
admission, strict memory isolation, live-model savings and sustained correct
ejection-free inference false. No production activation, model load, service
restart, commit, push, publication or CI occurred.

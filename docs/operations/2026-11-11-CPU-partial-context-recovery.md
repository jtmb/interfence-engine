# CPU partial context and speculative-owner recovery - 2026-11-11

> Follow-up: [actual CPU MTP process/draft/accept recovery](2026-11-11-MTP-processing-recovery.md)
> exercises token/hidden inputs, logits, sampling and partial proposal restoration.
> It corrects the nonempty-vocabulary CPU fallback owner; GPU/server/live-model
> gates remain open. This report's original results and failures are preserved.

## Result

The isolated native fixture now restores actual CPU target/draft context state
after **each context completes one microbatch and then returns native abort code
2 on a later microbatch**. It restores the MTP driver's host-control state,
speculative wrapper and exact caller-owned token/distribution vectors together.
The next real decodes match untouched native controls on all **2,048 output
components**, with exact canonical memory equality. No numeric/packed-byte gate
was weakened.

**This is not a deployed ejection fix or live-model acceptance.** The graph is
explicitly synthetic, contains no learned weights, and refuses weight-file
loading. Native decode, CPU scheduler, Q8 attention cache and recurrent tensor
writes are real. GPU recovery, actual MTP `process()`/`draft()`, allocation-failure
recovery and server request rollback remain unqualified. Production and retry
routes are unchanged.

## Preserved baseline and failures

The original baseline executes successful target-hybrid and draft-KV decodes.
The existing standard CPU abort callback is armed only after a successful native
microbatch has synchronized. A later microbatch returns native code2; the target
canonical state changes and the draft remains unchanged. It records52 callback
checks, one completed microbatch,1,008 target-state bytes and640 draft-state
bytes. It does not fabricate allocation failures or replace decode return codes.

- Baseline build1 lacked the existing `llama-cpp.h` RAII alias declaration. Its
  failed source/log/receipt remain. Adding that include produced
  `build-receipt-v2.json` and the passing `baseline-result.json`.
- Recovery build1 prepended wrapper identity fields and broke its existing
  aggregate initializer. Its failed source/log/receipt remain. Appending those
  default-initialized fields instead preserved the initializer and built
  **`build-recovery-v2.json`**. No runtime failure was hidden by that correction.

All receipts live under
`D:\Codex\strata\model-setup\2026-11-11-context-partial-v1`.
The baseline executable remains separate from the recovery executable. One
existing CPU/static build and its dependencies were reused, not copied into
evidence. Old builders must not be rerun over their retained backups.

## Adapter contract

`native_cpu_context_checkpoint.hpp` is an explicit CPU-host adapter. It captures
complete raw attention/recurrent tensor payloads, cache cells/heads/stream-copy
metadata, recurrent rollback indices/cells, output backing/views/maps, configuration
and counters. It invalidates derived graph objects/scheduler reuse and swaps in a
fresh staged batch allocator. The next decode rebuilds those derived owners.
It does not misuse the native disk-state format as complete request rollback.

`native_speculative_group_checkpoint.hpp` combines two CPU context snapshots with
the qualified MTP host-control snapshot, wrapper `dparams`/`impl_last`/`synth_probs`
and deep copies of caller-owned token/distribution vectors. Prompts are checked,
not overwritten. Result-vector identities and the explicit lease must match.

Group capture stages **all** components before publishing any checkpoint identity.
The native fixture refuses a late MTP-backend capture and a late visible-budget
capture, then successfully restores the older checkpoint after actual partial
processing. Those refusals therefore do not silently invalidate the older owner.

Restore synchronizes first and checks every component before consuming the group.
Commit uses host copies and non-allocating swaps without another cancellation
callback between component writes. This requires a **serialized, exclusive owner
boundary**; it is not a concurrent transaction API or proof of server cancellation
coordination. Unexpected native failure is not recoverable retry provenance.
Raw pointers to contexts/callers remain borrowed and must outlive the transaction.

Device/shared/training/cross-attention/active-adapter/backend-sampling owners are
unsupported and refuse; the MTP sampler adapter also refuses active grammar or
unsupported clone capabilities. Structural and64MiB visible-payload limits are
explicit. The fixture tracks **155,052 visible bytes**, including verification
copies of complete output backing. This is not exact allocator/host commitment
accounting. **Snapshots allocate memory; they are not memory savings.**

## Native qualification

`recovery-result.json`, using `build-recovery-v2.json`, records:

```json
{
  "state": "passed_real_CPU_partial_context_group_restore_not_live_acceptance",
  "group_completed_microbatches_before_abort": 1,
  "group_native_abort_return_code": 2,
  "draft_completed_microbatches_before_abort": 1,
  "draft_native_abort_return_code": 2,
  "context_restoration_qualified": true,
  "wrapper_result_restoration_qualified": true,
  "group_owner_cancellation_consumed_refusals": 4,
  "exact_native_continuation_output_components": 2048,
  "derived_graph_allocator_rebuild_verified": true,
  "GPU_or_trained_model_recovery_qualified": false,
  "runtime_retry_installed": false
}
```

Before continuation, native assertions require complete raw packed-cache/recurrent
tensor equality, complete target/draft output-backing equality, canonical memory
equality, restored target embedding/nextn values, exact caller token/distribution
contents, wrapper selection/configuration and MTP sampler histories. They check
cancellation, changed result owner, wrong lease and consumed replay refusals.
The fixture explicitly clears **only its own injected abort flag** before
continuation; active actual cancellation remains a restore refusal.

The separately rebuilt existing MTP host-control fixture also passes after the
staged-capture/preflight refactor:128 exact sampler continuations,64 restored
steps per sequence, both injected cleanup cases and all preceding refusals.
Its result is `native-control-v3-result.json` beside
`MTP-regression-build.json`. That result remains host-control-only; it is not
relabeled as context recovery.

## Objective and remaining gates

This closes the bounded CPU success-then-abort/context/wrapper prerequisite. It
does not identify the sampler cleanup defect as the cause of original ejections.
Never reinterpret all native `-2` or abort2 results as transient or enable an
automatic retry from this test alone.

Next qualify actual MTP processing/drafting, device state and real request/cancel
ownership, with admitted checkpoint costs and HTTP-thread tokenization admission.
Material live-model memory savings must precede sustained correct inference under
the unchanged emergency protections. Strict host-memory isolation remains failed;
real model savings and sustained ejection prevention remain unproven. No user-only
credential, decision or manual action blocks that engineering work.

## Final verification and preservation

- CPU contracts: **390 passed / one ownership skip** (391 scheduled), unchanged
  source during the suite. Repository checks:196 Python /20 skills /22 PowerShell,
  no failures. These are separate from the native recovery qualification above.
- Baseline, recovery and MTP-regression Jobs all positively retired, with exact
  process identities absent and no inference/GPU DLLs or listeners at the observed
  fixture endpoints. Both compile failures and all previous native failures remain.
- All214 protected hashes and25 active deployed module hashes match their original
  pins/descriptor. Inference DLLs are unchanged. The repository still has two
  previously pinned source-only native-workspace hooks, so current repository
  bytes are not all identical to the active deployment. An overbroad closeout
  assertion was preserved and reconciled against those exact historical pins;
  no source was reverted or deployed to hide the difference.
- The successful incremental build receipt inherited the previous build's `error`
  string. The raw receipt stays unchanged. `build-v2-outcome-reconciliation.json`
  explicitly links that copied field to build1, the checked build2 log/executable
  and the independent native exit0/retirement result. It is not a silent clean
  manifest claim or a reason to rerun an unchanged test.
- Final authenticated state is idle/unloaded, no private listener. The replaced
  paused goal and original real-model failure hash are unchanged. Two empty owned
  scratch directories were removed; reusable builds and unique evidence remain.

`final-verification.json` records these boundaries and keeps live-model savings,
strict memory isolation and sustained correct ejection-free inference false.
No production activation, registered model load, service restart, goal action,
workload closure, commit, push, publication or CI occurred.

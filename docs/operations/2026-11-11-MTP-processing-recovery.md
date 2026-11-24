# Actual CPU MTP processing recovery - 2026-11-11

## Outcome and limits

The actual native `common_speculative_process`, `common_speculative_draft` and
`common_speculative_accept` paths now pass bounded recovery qualification on a
**CPU synthetic graph**, not a learned model. The graph consumes native token and
hidden-state inputs, uses real Q8 attention/recurrent state, and produces logits
through deterministic fixture tables. CPU sampling and candidate distributions
are real. No registered model, weight file or GPU was loaded.

Both processing catch-up and drafting complete one real microbatch before a later
native abort2. Explicit context/MTP/wrapper/caller restoration passes full raw
tensor/output checks and exact continuation comparisons against untouched native
controls. This does **not** install a retry or qualify GPU, live server cancellation,
learned-model recovery, material memory savings or sustained ejection prevention.

## New unsafe boundary observed

MTP `process()` returns false after native catch-up failure; the server currently
throws with TODO error handling. MTP `draft()` has a void interface: its internal
decode-failure branch breaks the loop without removing proposals already produced.
The wrapper/server can then observe those nonempty proposal vectors.

The native fixture confirms this distinction: a later actual draft decode returns
2 after **two partial proposals total**, one per sequence, with corresponding
candidate distributions and changed draft memory. The explicit checkpoint removes
those partial results and restores the owners before controlled continuation.
This is not proof that every short draft is invalid or that this caused the
reported ejections. It is another reason arbitrary native errors must not become
automatic retry signals.

`server-MTP-boundary-source-audit.json` also records that server cancellation is
declined while yield compute is active, then matched by exact task ID at the
serialized release boundary. That source evidence is **not** an executed real
server cancellation/recovery test. Server source and retry routing are unchanged.

## Missing CPU owner corrected

The first native run successfully processed the initial target/draft batch but
then refused checkpoint capture: nonempty vocabularies initialize
`sampling.token_ids_full_vocab`, even with no backend sampler. The preceding
empty-vocabulary fixture had not exercised that owner.

The CPU adapter now validates that fallback table's vocabulary extent and identity
entries, charges/copies its payload, and restores it by ownership-preserving swap.
Active backend samplers and backend sampling views/counts still refuse. No sampler,
precision, graph math or production setting was changed to obtain support.

## Native evidence

Private root:
`D:\Codex\strata\model-setup\2026-11-11-mtp-processing-v1`.
Current manifest **`build-receipt-v4.json`**, result **`native-v3-result.json`**:

```json
{
  "actual_initial_MTP_process": true,
  "process_completed_microbatches_before_abort": 1,
  "process_native_abort_returns": 1,
  "actual_MTP_process_group_restore": true,
  "exact_process_continuation_output_components": 4352,
  "draft_completed_microbatches_before_abort": 1,
  "draft_native_abort_returns": 1,
  "partial_draft_tokens_before_restore": 2,
  "actual_MTP_draft_group_restore": true,
  "exact_candidate_distribution_components": 180,
  "restored_native_draft_tokens": 6,
  "actual_accept_verification_components": 256,
  "actual_verified_accept_continuation": true,
  "active_cancellation_restore_refusals": 2,
  "consumed_group_replay_refusals": 2,
  "tracked_visible_payload_bytes": 200696,
  "GPU_recovery_qualified": false,
  "server_request_recovery_qualified": false,
  "runtime_retry_installed": false
}
```

The4,352 comparisons include target/draft embeddings, nextn outputs and logits.
All candidate IDs/logits/probabilities match exactly. Actual target verification
and MTP catch-up then run, followed by actual `accept()` selecting two different
sequence-owned verification rows (256 components). Canonical target/draft memory,
host carryover and counters match the untouched control.

The caller performs the existing native speculative-tail removal before
re-evaluating proposals, and asserts exact preservation of the accepted draft
prefix. Only the fixture's injected abort flag is cleared; an active cancellation
refuses restore. Qualified mode here is nonshared, single-head MTP with CPU
probabilistic sampling, two sequences and fixture-sized contexts. Chained/shared
heads, grammar/backend samplers, real allocation failures and concurrent owners
are not qualified by this test.

The200,696-byte figure is tracked visible snapshot payload, **not exact allocator
or host commitment accounting and not memory savings**. Checkpoints allocate
memory and still need admitted live costs before integration.

## Failures retained, not relabeled

- Initial read-only observer preflight refused an ambiguous encode/decode anchor;
  correction scopes it to decode only. The observer increments a test-only counter
  in the existing abort branch without changing native return statuses.
- Build1 supplied a CPU buffer type to the backend-taking allocator. Its type
  error/source/log remain. Build2 uses the existing buffer-type allocator.
- `native-result.json` remains failed/exit1 for the missing fallback owner.
- `native-v2-result.json` remains failed/exit1: process/draft restores and the
  continuation comparisons passed, but the final catch-up failed native-1 because
  the fixture omitted normal speculative-tail removal. Build4 adds that existing
  caller step **and** an exact accepted-prefix preservation assertion. The final
  acceptance gate was not removed or relaxed.

All distinct source/executable/receipt stages remain. The existing CPU/static
build was reused; no build/cache copies or old-builder replays. The preceding CPU
group fixture also passes after the fallback-owner extension, independently
retaining its2,048 exact continuation-component gate.

## Next gate

Qualify device-backed context/MTP ownership and actual server request/cancellation
transactions, including failure provenance, result publication and checkpoint
admission. Do not connect the current abort or speculative-error paths to retries.
HTTP-thread tokenization admission, strict host-memory isolation, material
live-model savings and sustained correct guarded inference remain open. There is
no user-only credential, decision or manual action blocker.

## Final verification

**397 CPU contracts pass / one ownership skip** (398 scheduled), with unchanged
tested source. Repository checks pass199 Python /20 skills /22 PowerShell files.
These checks are separate from native processing qualification.

All214 protected hashes and25 active deployed module hashes match their original
pins/descriptor; inference DLLs and the two preexisting source-only diagnostic
hooks are unchanged. Original, failed and current source/executable/declaration
pins reconcile to exact retained backups; no old receipt was rewritten.

All four native Jobs positively retired and exact process identities are absent.
The two failed outcomes retain exit1; final processing and preceding-group
regression retain exit0. No inference/GPU DLLs or fixture listeners were present
at the observed endpoints. Final authenticated state is idle/unloaded, no private
listener; the replaced paused goal and original real-model failure hash match.
Two empty owned scratch directories were removed; reusable build/evidence remains.

`final-verification.json` keeps GPU/shared/chained/backend/grammar/allocation/
server-request recovery, strict memory isolation, material live-model savings and
sustained ejection prevention unqualified. Production/retry routes, guards,
profiles, workloads and completed work were not changed. No model load, service
restart, goal mutation, commit, push, publication or CI occurred.

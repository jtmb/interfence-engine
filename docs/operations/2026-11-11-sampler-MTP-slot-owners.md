# Sampler view ownership and native MTP/slot control checks - 2026-11-11

> Follow-up: [one-shot MTP host-control checkpoint](2026-11-11-MTP-host-control-checkpoint.md)
> restores driver/CPU-sampler/batch control state and qualifies injected clone
> cleanup with target-scoped MSVC exception handling. Actual context/device/wrapper
> recovery and live-model acceptance remain open.

## Result

Native tests reproduce and repair two sampler snapshot ownership defects in the
isolated source:

1. `common_sampler_clone()` copies `cur` but initially keeps `cur_p.data` pointing
   into the original sampler's vector.
2. Both the first head-rebasing correction and the existing copy path lose a
   nonzero active-view offset. Actual native XTC produces an observed offset15.

The final clone/copy correction preserves the active offset and candidate
size/selected/sorted metadata. The native fixture passes source retirement,
independent clone sorting, recursive/empty clones,128 exact continuation checks
and four invalid-view refusals. Actual MTP control methods and the actual server
cancellation/release branch also pass their bounded owner checks.

**This is not a diagnosed cause of the reported ejections or a live-model fix.**
No production binary/profile changed. Actual partial decode, complete MTP
checkpointing/device samplers, live savings and sustained correct ejection-free
inference remain unqualified.

## Sampler regression and correction

The first native test observes the clone's vector is distinct while its candidate
pointer aliases the source. It stops before freeing/reallocating that source;
there is no intentional freed-pointer dereference or induced crash. That native
result stays **failed**, exit1, with positive Job retirement.

The first candidate rebases to the new vector head and passes head-view checks.
Review then finds `llama_sample_xtc_apply()` can advance `cur_p.data`. The expanded
fixture invokes actual XTC and observes offset15. Clone and copy both lose that
offset, so the expanded native result is also **failed**, exit1. The earlier
head-only pass is retained, not generalized to all sampler views.

The final candidate validates the active view inside its owned vector and
preserves that offset in both clone and copy. Validation runs before any copy
destination mutation. Null/nonempty, oversized, misaligned and foreign-storage
views are refused explicitly rather than silently snapshotted. Empty nullable
views and valid owned slices remain supported. No sampler filter, numerical
policy, seed, history, precision or reasoning-budget setting changes.

With the original source retired, the fixture verifies the clone's owned active
candidates remain readable. Native distribution/penalty/reasoning-budget/history
transitions and rejection RNG match the existing native copy oracle for128 steps
using fixed synthetic logits. These are exact component checks, not natural
model output, broad grammar qualification or a sampler serialization contract.
Performance counters retain their existing clone semantics.

## Actual MTP object, without inference

The test constructs real target/draft `llama_context` objects in **vocab-only**
mode and the actual `common_speculative_impl_draft_mtp`. It asserts both contexts
have no scheduler or memory module; the metadata model refuses weights/graphs.

Seeded native pending/verification/chain hidden rows and batch indices remain
unchanged across a pressure refusal. The real `accept()` method copies the
selected verification row into only the requested sequence's carryover; invalid
IDs preserve it, and a large accepted count clamps to the last available row.
Common sampler histories remain separated between sequences.

The actual getter still reports **no checkpoint support**. No `get_state`/
`set_state` implementation, incomplete rollback, or retry of unknown outcomes is
installed. This test does not execute MTP `process()`/`draft()`, context decode,
GPU/backend samplers, shared-memory/head-chain inference or a complete MTP state
restore. Seeded rows are fixture inputs, not model-generated hidden states.

## Actual server cancellation branch

A compile-time-only friend fixture enters real
`server_context_impl::process_single_task(CANCEL)` and `server_slot::release()`/
`reset()`, with the pressure selector enabled **inside that owned test process**.
It uses real slots seeded in generating state and the same vocab-only contexts.

- A mutating cancel is declined while yielding; no slot is released.
- At a synchronized non-yielding boundary, only matching task100 retires, once.
- The ordinary slot's cached prompt and previous owner remain; the peer's active
  owner, prompt, sampler pointer/history and generated-token buffer are unchanged.
- Reusing the first slot for task102 makes a stale cancel for100 harmless.
- Final matching cancels retire both remaining owners once, with exact callbacks.

These are actual server control/lifecycle methods, **not a simulated release
adapter**, but their generating state is seeded. They do not prove ownership
after actual partial computation or in-flight GPU abort. Stateless/multimodal
cleanup and full HTTP request execution are not qualified here.

## Evidence and remaining work

Private root: `D:\Codex\strata\model-setup\2026-11-11-sampler-owner-v1`.
Current manifest: **`candidate-sliced-build-receipt.json`**.

- `baseline-result.json`: observed original clone alias, failed/exit1, retained.
- `candidate-result.json`, `candidate-slot-result.json`: earlier head-view passes;
  do not promote them as sliced-view qualification.
- `head-fixed-sliced-result.json`: actual XTC offset15 lost, failed/exit1, retained.
- `candidate-sliced-result.json`: current native sampler/MTP/actual-slot pass.
- `before-*`, `baseline-sampling.cpp`: preserved source and distinct executable
  manifests reconcile each stage without rewriting old receipts.

Two fixture build failures are preserved: the root executable's JSON include path
and direct member access through an opaque server-side context. The corrections
reuse the existing vendor header and public `llama_get_model`/`llama_synchronize`
APIs. No dependency download, public API change or driver adjustment occurred.

The previous CPU/static build is reused; fixture hooks are compile-time gated.
Inference DLLs remain unchanged. Previous source pins that cover the now-extended
server/CMake files remain historical, with exact backups and current pins, not a
blanket old-manifest match.

Next qualify actual `llama_context` partial-processing ownership, the complete
MTP pending/verification/chain/common/backend-sampler checkpoint capability, and
HTTP-thread admission before guarded whole-model testing. The unsafe post-submit
`-2`/abort2 path and failed strict memory-isolation gate remain visible. No manual
user action or decision blocks the next engineering step.

## Final verification

377 CPU tests pass, one deliberate ownership skip (378 scheduled). Repository
checks pass189 Python syntax files /20 skills /22 PowerShell files. All214
protected hashes and25 deployed modules match; inference DLLs are unchanged.
Retained baseline/intermediate/current source and executable pins reconcile.

All five distinct native Jobs positively retired; exact PIDs are absent. The
two observed regression results remain failed/exit1, not relabeled successful
because their harnesses expected the failure. No fixture listeners or inference/
GPU DLLs remain. Final controller inspection is idle/unloaded with no private
listener; the replaced goal and original failure report are unchanged.

Two empty owned scratch directories were removed. The single reused CPU build
and unique failure/pass evidence remain. `final-verification.json` explicitly
keeps actual partial decode/in-flight abort, full MTP/device checkpointing, strict
memory isolation, live savings and sustained ejection-free inference unqualified.
No production activation, model load, service restart, commit, push, publication
or CI occurred.

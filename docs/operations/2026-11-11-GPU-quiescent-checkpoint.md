# GPU state restore at an owned microbatch boundary - 2026-11-11

## Qualified result

Actual native GPU target/draft MTP contexts now recover from **three explicitly
owned cancellations after partial computation** on the existing synthetic graph.
The target decode, MTP catch-up and partial draft each complete one GPU microbatch
before the next admission returns native abort2. Explicit group restore then
continues against untouched GPU and independent CPU controls.

| Gate | Observed result |
| --- | --- |
| Bitwise GPU continuation comparisons | 13,056 |
| Independent CPU numeric comparisons | 13,056 at unchanged0.002 |
| Maximum GPU/CPU absolute error | 0.000137838768 |
| Actual-input Q8 write bytes, including scales | 9,792 exact |
| Restored groups / success-before-cancel / owned cancel returns | 3 /3 /3 |
| Active-cancel / consumed-replay / wrong-owner refusals | 3 /3 /4 |
| Late failed captures preserving the earlier checkpoint | 2 |
| Partial draft tokens removed / resumed proposals matching controls | 2 /6 |
| Candidate ID/logit/probability / accepted-row comparisons | 180 /256 |
| Boundary token-accounting changes | 0 |
| Injected partial-transfer poisoned owners / decode refusals | 2 /2 |

This is **bounded synthetic GPU recovery qualification**, not production
deployment, actual server-request recovery, memory savings or proof that the
reported real-model ejections are fixed. No learned or registered model was
loaded. Production remains `recovery-accounting-2026-11-10`, with no new retry
route, service restart, model-setting change or weakened emergency protection.

## Ownership and failure contract

- Shared snapshot metadata uses an explicit transport capability. The default
  CPU capture path still refuses GPU contexts. Dense default Vulkan buffers on
  the selected device are supported; sparse/foreign buffers are not silently
  admitted. Per-tensor transfer limit16MiB and aggregate visible limit64MiB remain
  explicit; the fixture uses a4MiB visible budget.
- Cancellation is at an exact context/identity/lease/callback owner boundary,
  synchronized **before** the next `mctx->apply()`. It is not in-flight Vulkan
  preemption. Scheduler-only synchronization preserves queued-token/performance
  accounting at this boundary and transport restore preflight.
- Capture stages all components before publishing identities. Restore completes
  every group/caller/control/context/cancellation preflight before device writes.
  Each device transfer is read back and compared before committing host metadata.
- Host output buffers retain their exact identity, base, type and complete extent.
  Transport restore refuses changed output ownership before writes, then restores
  the existing backing in place. Borrowed owner lifetimes require exclusive
  serialization. CPU-default output restoration remains unchanged.
- An injected failure on the second transfer follows a real successful first
  device write. Both contexts become poisoned and refuse subsequent decode with
  native-3, with no additional observed GPU computation or transfer retry. Unknown
  mutations require retirement, not rollback or recovery claims.
- Native2/-2 alone is not owned cancellation provenance and is not retryable by
  this result. No production code retries arbitrary native errors.

The fixture preserves full raw tensor roots, canonical memory, complete host
output backing, MTP control/samplers, wrapper parameters and caller-owned result/
distribution vectors. It removes partial proposals before rebuilding derived
graphs/allocator state and verifying fresh continuation and acceptance.

**242,904 tracked visible snapshot bytes** and **104,476 checked initial owned
bytes** are not exact allocator/host commitment bounds or memory savings. Snapshot
storage itself costs memory. Production-sized snapshot admission remains open;
the16MiB tensor limit must not be bypassed by reducing the user's131072 context.

Qualified mode remains nonshared/single-head/two-sequence MTP, synthetic context256,
microbatch4 and probabilistic CPU sampling. The pinned Vulkan DLL and shader bytes
are unchanged. Observer callbacks synchronize/split graphs; this is not async
performance or broad learned-model quality evidence.

## Preserved failures and corrections

Private evidence root:
`D:\Codex\strata\model-setup\2026-11-11-gpu-checkpoint-v1`.
Current **`build-receipt-v5.json` / `native-v4-result.json`** pass. Three earlier
native failures retain exit1, their executables/source/logs and original results:

1. Build2 fails complete restored-byte equality. Build3 adds only a diagnostic and
   reproduces it: all device tensors match, but output allocation grows the total
   from104,476 to104,540 bytes. The pinned Vulkan host allocator adds32 bytes on
   each allocation; asking it to allocate an existing reported size adds padding
   again for both contexts. The fix retains exact output owners rather than
   subtracting backend-specific padding or weakening full-byte equality.
2. Build4 passes complete restoration at both target/catch-up stages, then fails
   the transfer-fault test. Its setup helper appended caller prompts, so ownership
   preflight correctly refused before reaching any transfer. Build5 uses native
   target/MTP processing without that helper side effect and explicitly checks
   unchanged prompt owners before injecting the second-write fault. The ownership
   and poison assertions remain intact.

Build1 remains an **unrun intermediate**. Source inspection before spending a run
found that full context synchronization finalizes queued-token counters. Build2
replaced it with scheduler-only boundary synchronization and accounting assertions.
No old builder or result was overwritten to obtain a passing label.

## Verification and remaining work

- Full current CPU suite: **413 passes /one deliberate ownership skip** (414
  scheduled), distinct from native GPU execution.
- Current shared-core CPU native regression: **2,048 exact continuation components**
  and four owner/cancellation/consumed refusals pass, no GPU/inference DLL loaded.
  The earlier build2 CPU regression also passes and remains separate evidence.
- Independent saved-result Q8 reanalysis passes all9,792 bytes;28 deliberate
  evidence corruptions refuse. The successful GPU run was not repeated.
- Native success exits0, synchronizes/retires all context/model/checkpoint owners,
  unloads the Vulkan module and leaves an empty owned Job. This does not retroactively
  turn the earlier failed runs into successes.

Closeout verifies **214 protected hashes /25 active deployed modules unchanged**,
all runtime DLL pins unchanged, and all five builds' source/executable maps plus
declaration/revision pins reconciled to exact retained backups. All four GPU and
two CPU Jobs retired; exact PIDs are absent. Final authenticated controller state
is idle/unloaded with no private listener. The replaced paused goal, completed work
and original model failure remain preserved. After retirement,523,184 bytes of
only child-scoped regenerable AMD cache and five empty tmp directories were
removed. Reusable build dependencies, failures and durable evidence remain. No
global/user cache, model/goal/service/profile/settings/guard/workload action,
commit, push, publication or CI occurred.

Next qualify **actual server request identity, concurrent cancel delivery and
result-publication ownership**, plus admitted production-sized snapshot costs.
Driver/allocation failures, in-flight GPU cancellation, shared/chained heads,
backend/grammar samplers and HTTP-thread tokenization admission remain open.
Strict memory isolation still fails historical gates. A separately qualified
live allocation treatment must show material model memory savings, then sustained
correct guarded inference, before claiming ejection prevention. No user-only
decision, credential or manual action blocks the next engineering step.

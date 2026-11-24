# CyberTiel adaptive-RAM integration plan — 2026-11-14

Status: **source checks and activation completed; live mapped load, RAM adjustment
and first/repeated reply checks passed; native OpenCode coding and performance
qualification continue**. The user removed the former installation blocker.
See root `HANDOFF.md` for measured results and the current checkpoint. Source
tests alone are not a load/performance claim.

## Why the current profile does not adapt physical RAM proactively

The 2026-11-14 current-condition test established successful loading, two correct
replies, prompt reuse and clean retirement. It did not establish proactive RAM
adaptation. GPU request backpressure and physical working-set control are separate
mechanisms.

Source-backed integration gap:

1. `scripts/runtime/cybertiel_model.py::managed_candidate_plan()` attaches
   `allocation_capabilities` to three earlier identities, excluding the installed
   `MANAGED_FASTEST` identity.
2. `scripts/runtime/guarded_qwen_backend.py` invokes
   `prepare_interactive_allocation()`, but without capabilities that function
   deliberately retains the saved `--load-mode none` recipe.
3. `scripts/runtime/physical_residency.py::create_physical_residency()` requires
   both an explicit working-set adapter capability and an effective mapped
   allocation. The installed profile supplies neither.
4. `scripts/checks/test_allocation_adapters.py` exercises the effective mapped
   managed path for `MANAGED_FAST` and `MANAGED_FALLBACK`, not the newest identity.
   Existing unit tests therefore did not catch the integration omission.

The global `adaptive_residency_enabled` setting is not evidence that either
mechanism is available on a particular runtime. The prior completion claim was
too broad. This is an integration/coverage defect, not proof that the hardware
cannot run the model under the owner's current conditions.

## Scope and invariants

- Restore supported, measurable RAM adaptation without closing ChatGPT or any
  other application, dropping global caches, stopping WSL or resuming old goals.
- Keep installed weights/all experts, 131072 context, Q8 target/draft KV, CPU BF16
  vision, placement, batch/ubatch, threads, sampling/thinking and prompt-cache
  capacity/checkpoints unchanged. Do not vary MTP: the current installed recipe
  uses maximum 3/draft ubatch 32; this task does not qualify earlier MTP changes.
- Preserve existing RAM/commit emergency values, dedicated/shared GPU admission,
  paging, telemetry, native/hardware-error, authentication, ownership and
  retirement checks. No driver, BIOS, power, pagefile or engine replacement.
- Reuse the existing allocation and working-set adapters. No general memory
  manager, hot GPU-layer/context resizing, new checkout or duplicate engine.
- File mapping can reduce private CPU-weight copies; working-set bounding controls
  physical residency, not private commitment. Neither reserves system RAM or
  guarantees survival against arbitrary external allocations. Paging can cost
  substantial latency; disclose it instead of promising 70–75 tok/s.

## Ordered implementation

### 1. Freeze the current state and a reversible candidate

Capture current Git revision/diff and exact hashes of the live catalog, selected
profile, descriptor, deployed modules, settings, executable and runtime receipts.
Preserve existing dirty `opencode.json` and documentation changes.

Keep `cpu16-u256-mtp3-t10-cache-v1` and its historical plan/profile immutable.
Introduce one versioned adaptive candidate derived from its exact recipe, rather
than silently changing that historical identity. The candidate adds the existing
`llamacpp-file-backed-v1` and `windows-pageable-working-set-v1` capabilities. Its
saved allocation recipe remains explicit; the reviewed interactive transformation
records the effective `none` → `mmap` change and original argv hash.

Use declarative model/runtime metadata only. Generic allocation, guard, provider,
benchmark and UI code must not acquire a CyberTiel/model-family special case.
Future profiles must explicitly declare their reviewed allocation policy or a
truthful unsupported reason; do not automatically map unreviewed backends.

### 2. Wire and report the effective behavior

Primary changes: `scripts/runtime/cybertiel_model.py` and its exact candidate
profile/verification path. Reuse `allocation_adapters.py`,
`physical_residency.py` and the existing `GuardedQwen` launch integration.

Require complete parent artifact/environment/receipt validation and exact child
reconstruction; a matching profile ID or reconstructed argv hash alone must not
authorize the candidate. Keep benchmark paths separate: interactive transformation
must not silently alter a benchmark recipe or its policy.

Expose explicit per-load status through `GuardedQwen.snapshot()` and existing
controller/UI fields:

- saved versus effective weight-loading mode;
- RAM-adaptation support/enabled/active state and an unavailable/disabled reason;
- target free RAM, effective working-set cap, verified adjustments, recovery
  deferrals and sample time when supported;
- separate GPU request-admission feedback, avoiding a single misleading
  "adaptive enabled" success label.

Confirm native logs actually resolve to `mmap` and mapped CPU buffers. A requested
flag or configured adapter alone is not proof that the loader used file-backed
weights. Missing/contradictory evidence blocks qualification rather than causing
an unverified fallback or allocation retry.

### 3. Close CPU-only coverage before live deployment

Extend existing tests, not a second framework:

- `test_allocation_adapters.py`: new candidate maps interactively; exact original
  profile/parent remain unchanged; only the authorized allocation transformation
  occurs; forged settings/assets, missing capabilities and unknown adapters refuse.
- `test_physical_residency.py`: adapter creation for the new recipe, exact-owner
  checks/readback, tightening, minimum budget, bounded refill/hysteresis, unknown
  telemetry/commit/paging refusal and disabled/unsupported cases.
- `test_cybertiel_prompt_cache.py`: cache4096/checkpoints8 and protected recipe
  settings unchanged; new metadata cannot regress the historical identities.
- `test_qwen36_allocation_guard.py` and `test_residency_policy.py`: unchanged
  emergency/admission and GPU request behavior; mapped read faults are not
  mislabeled as evidence of pagefile writes.
- Relevant backend/controller snapshot tests: explicit active-versus-unavailable
  RAM-control state, including teardown and errors.

Run repository checks and existing Windows synthetic mmap/owned-child cap/restore
fixtures. Verify mapped/private data hashes survive bounding and restoration and
that the exact child retires. Synthetic success remains distinct from model proof.

### 4. Stage coherently at a safe boundary

Only after source checks pass and execution is authorized, recheck authenticated
connected/idle/unloaded status and exact controller ownership. Preserve active
work if that boundary is unavailable. Do not switch the model serving this
assistant or use another session's startup to pause a goal.

Stage the minimal reviewed module set and candidate profile with before/after
hashes and a compare-and-swap rollback receipt. Update descriptor hashes
coherently; select only CyberTiel's catalog binding provisionally. Preserve its
OpenCode alias, credentials, unrelated model entries/default and MCP policy.
Restart only the owned idle controller if necessary to activate deployed Python
changes; do not restart OpenCode merely to apply configuration.

Rollback restores only this transaction's matching bytes at another verified
idle boundary. A concurrent catalog/module edit is a conflict to preserve, not
permission to overwrite it. Keep original failures and deployment receipts.

### 5. Validate current-condition operation and actual RAM control

Predeclare one finite functional run: one owned load, at most six completion
requests including native tool continuations, 180 seconds per request, a 15-minute
observation window and a 25-minute overall deadline. Keep the existing 90-second
native startup limit; do not extend a failed position or repeat it unchanged.

Use frozen inputs and an independent oracle, with ChatGPT and all existing apps
left running. Include initial/repeated prompt correctness, real OpenCode read/tool
round trips against an isolated owned fixture, and later continuation on the same
backend PID/creation time. Preserve normal sampling/thinking and record actual
prompt/output/cache counts, native timings and client latency separately.

Acceptance requires:

1. Effective `mmap` confirmed by native evidence; physical adapter present with
   truthful telemetry, not merely an enabled setting.
2. Correct natural completions and working prompt reuse without hidden full
   reprocessing or damaged conversation/tool state.
3. No emergency/ownership/native-error violation, unchanged captured settings,
   and positive final model/action/telemetry-worker retirement.
4. Under naturally occurring pressure within the declared window, verified
   working-set bounds and subsequent correct inference on the same model owner;
   recovery must obey existing demand-aware hysteresis/refill limits.

If normal host conditions never trigger a bound, report **wired and functional;
live pressure response unexercised**, not full adaptive-RAM acceptance. Do not
allocate a system-wide memory hog, change production targets or use invented
telemetry to force a green result. A controlled full-model pressure experiment
requires its own explicit approval and a frozen, reversible memory envelope.

Record RAM availability, owned working set/private commitment, GPU memory,
page-in/page-out counters, verified control actions and latency without adding
overlapping memory counters together. Do not promise a fixed free-RAM target if
external applications prevent it.

### 6. Performance, finalization and documentation

Separate functional/pressure acceptance from speed qualification. Any 70–75 tok/s
claim still requires the existing independent correctness and sustained-output
requirements, fresh matched ordering, complete eligible positions and honest
cache/cold/suffix/native timing semantics. Do not reuse the prior short answers
or compare different prompts as a matched speed result. New mmap benchmark work
needs an exact declared recipe and unchanged strict benchmark guards; the
interactive adapter must not become a benchmark exemption.

Disclose normal-load and pressure-load latency/throughput, commit and physical
residency tradeoffs independently. Do not silently accept an observed material
regression merely to finalize. Leave the candidate provisional or roll back on
failed correctness, ownership, guard, cache or applicable acceptance gates.

After qualification, update the deployment snapshot, operation report and current
status with the actual candidate identity and limits. Keep the original evidence
and the 2026-11-14 current-condition result intact. Commit/push only with applicable
authority; this planning request does not publish anything.

## Output/storage discipline

Work in the existing WSL checkout. Before tests, reconcile the repository's
retained output and complete peak against its shared 50,000,000,000-byte ceiling.
Use the declared H-backed artifact root for new generated test evidence/caches;
do not duplicate dependencies/builds or relocate active runtime/private state
from its owned D: roots. Initial implementation needs no native build/download.

Budget at most 256 MiB additional generated test output, including the synthetic
fixtures and bounded receipts; account for the live controller's native logs too.
Keep unique failures and minimal evidence, clean only verified inactive owned
regenerable scratch, and report exact removed/retained paths and bytes. If a safe
budget cannot be met, resolve it before starting the dependent stage.

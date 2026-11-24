# File-backed interactive weight residency — 2026-11-10

> **Later correction:** the resumed job subsequently hit a real physical-RAM stop;
> a proactive physical-residency follow-up was installed, but its same-job retry
> hit commit capacity before readiness. See
> [the newer physical-residency report](2026-11-10-proactive-physical-residency.md).
> Earlier successful turns/healthy snapshots here are not durable acceptance.

> **Follow-up,17:52UTC:** the owner explicitly authorized resuming the paused goal.
> One native resume transferred the same task to one running successor with an
> active goal. The12:18UTC pause/closeout below is preserved historical evidence,
> not the current permission or job state. See the owner-authorized follow-up.

## Correction to the earlier capacity conclusion

The owner correctly challenged the conclusion that they must close workloads or
free6–8GiB of commit because LM Studio could still load and work. The earlier
67MB stop was real **for our forced allocated recipe**, not proof of an
irreducible model requirement. The previous28–30GiB recommendation is superseded.
All user workloads, pagefile settings and LM Studio originals remain unchanged.

Source inspection found the managed profile forces `--load-mode none`, allocating
about8067MiB of private CPU model weights in addition to GPU/driver allocations.
The same existing pinned loader can map those CPU weights read-only from the GGUF,
instead of duplicating them in private commitment:

- Native `llama-model.cpp:1950–1980`: mapped host pointers versus real allocated
  backend tensor buffers.
- Native `llama-mmap.cpp:596–603`: `PAGE_READONLY` and `FILE_MAP_READ`, not a
  copy-on-write mapping that would reserve a private full-file copy.
- Native loader retains bounded16MiB GPU uploads and disables eager full-file
  prefetch; no new engine, kernel, driver or download was needed.
- LM Studio's documented `tryMmap` lets the OS handle paging; its model config
  inspection also found explicit mmap support. No LM Studio chat/credential data
  was read and no settings, files or residency were changed.

File-backed pages can be reclaimed/refaulted by Windows while the model remains
loaded. This provides actual adjustable CPU-weight residency under memory pressure,
not merely a larger kill threshold or a claim of hot GPU-layer migration. Disk
faults/I/O may cost latency when active pages exceed available physical RAM; no
new speed claim or automatic quality/profile promotion is made.

## Modular implementation

`scripts/runtime/allocation_adapters.py` exposes `register_allocation_adapter` and
metadata-driven preparation/restoration. Reviewed compatible recipes declare
`allocation_capabilities`; generic orchestration has no model-name/count branches.
The current llama.cpp adapter changes **only** `--load-mode none` to `mmap` in an
effective interactive plan. Original saved profiles remain byte-for-byte intact.
Unsupported/unreviewed runtimes retain their saved allocation with an explicit
explanation, not a guessed transformation.

The adapter records original/effective modes and original argv SHA256. Validation
restores and checks the entire pinned baseline recipe/runtime/artifact, then checks
the exact transformation. Recomputing a forged argv hash cannot bypass independent
context/cache/placement validation. Original preflight GPU/ReBAR evidence remains
recorded. Benchmark recipes do not take the interactive transformation.

Weights/precision,131072 context, target/draft KV caches, MTP, vision encoder,
CPU/GPU placement, threads, sampling, authentication/ownership and emergency limits
are unchanged. Native Memory guards now displays **effective weight loading**
separately from the saved profile. The earlier shared-growth/log-size ejection
repairs remain active; their original failures are preserved.

## Live GPU-target correction

The first mapped load succeeded, but its live check exposed request starvation:
the old1GiB GPU reserve was a permanent new-request barrier when free VRAM was
only~23MiB short, despite healthy RAM/commit. The coordinator paused only its
resumed job and normally unloaded once for correction; not a spontaneous ejection.
Normal retirement report SHA256:
`9a17b10b7b753a6092dad7bf903184586e9115b6ba2db0a6c1d31a14e072dd49`.

Feedback now learns a stable live GPU **request** target only with healthy
RAM/commit/paging and free GPU memory above an explicit minimum. Saved1GiB
**load-admission** reserve remains unchanged. Learning uses the configured
settling duration/margin; critical/unstable pressure cannot be learned away.
Visible `pressure_gpu_minimum_headroom_bytes` defaults to64MiB and controls
backpressure, not unloading. Native/hardware/200MB emergency checks and benchmark
rules remain. The app displays the effective target alongside admission policy.

## Checks and activation

- Final runtime CPU suite: **237 passed, one deliberate ownership-mutex skip
  (238 scheduled)**. Includes exact transformation/forgery checks, both reviewed
  recipes, future-adapter registration, unchanged profiles and strict benchmarks.
  Live starvation replay, GPU minimum, unstable-pressure refusal and legacy schema
  migration are covered too.
- Windows native read-only mapping fixture:64MiB file, only131072 bytes additional
  private commitment—not a64MiB private copy. This is a CPU allocation-mechanism
  check, not model inference or full workload acceptance.
- Native Rust release/locked/offline: **21 passed**. Repository:118 Python files,
 20 skills and22 PowerShell files passed.
- An expanded historical-screen audit additionally exposed28 existing frozen-domain
  declaration refusals. The installed **old** source reproduces the same refusal.
  A full old-source54-test run confirms the same28 refusals (26 pass).
  Those failures/logs are retained; historical pins, benchmarks and evidence were
  not changed to make them pass. The current runtime suite is reported separately.
- Final24-file deployment:
  `D:\Codex\strata\runtime\file-backed-residency-final-2026-11-10`.
  Existing `cybertiel_model.py`, `guarded_qwen_backend.py`,
  `residency_policy.py` and `interactive_guard_settings.py` changed; added
  `allocation_adapters.py`. Original runtime/descriptor/app retained.
- Native app SHA256:
  `ab279789e1bb3fa735919a0a6ab780f503e0cfb59e9cce11ce8a7051c0e017b9`.

The same successor job `ses_e3b15081effer3BKxGI4Xz4BwX` received one new authorized
resume for this **changed allocation treatment**, input
`msg_1c5453a45001989QI0X2gxImA4`. No duplicate session, completed writes replay or
unchanged failed load retry. Admission is not proof of successful inference;
record the observed native loading/generation/tool outcomes separately.

After controlled feedback correction, the same job resumed with input
`msg_1c55032dd001cYVNMFPCFaTuhc`. Native health confirmed ready, same131072 context;
logs show `load_mode = mmap`/`CPU_Mapped` buffers. Connected MCP observed the
correct loaded model with one inference request in flight. Final feedback is
`monitoring`/accepting, with two measured GPU-target adjustments—not stuck behind
the1GiB target. Observed private commitment~18.2GiB versus26.0GiB before, with
~4.2GiB commit headroom during the request. These are capacity observations, not
matched speed/quality results. Preserve active work; do not unload to finish docs.

**Actual same-job acceptance:** after that final resume, six new completed model
responses issued completed native shell/read tool calls, including import/tool
registration inspection and the interrupted test-work inspection. New token usage
and native prompt processing/cached-context progress are observed. The controller
remains loaded/ready, no guard error, with seven requests already observed and
another in flight. Shared-reference and GPU-target adaptations happened live
without terminating the model. This is genuine resumed work, not just an accepted
prompt or a model-ready snapshot. The NSFWBase project's full completion/quality
is still that running session's responsibility, not claimed by this repair.

Final read-only verification at 12:08 UTC observed **11 completed tool-call round
trips**, 12 controller requests and one request in flight, with the same backend
PID/creation time. Feedback remained `monitoring`/accepting, with three live GPU
target adjustments and one learned shared-memory reference. The effective request
target was 339,701,248 bytes; the saved load-admission reserve remained
1,073,741,824 bytes. Native Memory guards was captured by target-window-only
screenshots and inspected; navigation was scrolling only, with no settings save
or lifecycle action. The installed README was backed up before updating it.

Private `same-job-final-evidence.json` records message IDs, completion/tool states
and token totals without reasoning, prompts, tool arguments or outputs.
`native-final-evidence.json` records authenticated controller telemetry and exact
process identity. `final-verification.json` and `final-cleanup.json` consolidate
installed/source integrity and retained active/rollback/failure evidence. No
active model was unloaded to produce a result report; an active run's missing
`result.json` is expected until retirement.

## Earlier handoff stop: existing paused goal, not another ejection

The same job ultimately completed **15 fresh assistant/tool-call round trips**,
including successful writes, before automatic compaction triggered Hey Dummy's
fresh-chat handoff. Handoff refused the existing non-restart goal pause, producing
`Hey_Dummy! goal is paused intentionally or by a safety limit; resume it explicitly before handing off.`
The supported read-only goal RPC confirms its unchanged reason:
`The session failed: Inference controller: model stopped: shared GPU growth hard limit`.
That is the original ejection's pause (updated1794306428794), not a new runtime
error. The goal still has rounds0/max50; neither objective nor budget was changed.

At12:18UTC native status is still loaded/ready/monitoring,15 requests/zero in
flight, no guard reason or last error. The session is idle/failed at handoff, not
currently running. The repair therefore proves successful allocation and genuine
resumed tool work, **not continuous job completion**. No duplicate successor was
created; completed project writes remain in place. No project code was changed by
the repair coordinator.

Per goal-preservation rules, a non-restart safety/error pause must not be cleared,
resumed or bypassed without explicit owner authority. The next action is native
`/goal resume` in the existing job after authorization, not another model load or
duplicate prompt. Leave the resident model to its unchanged idle policy; do not
keep it alive, unload it for a report or manufacture a running state.

`same-job-goal-pause-blocker.json`, `native-goal-stop-followup.json` and
`final-closeout.json` supersede earlier activity snapshots while retaining them.
Final integrity checks matched all24 deployed modules and132 protected inputs;
the two authorized app/descriptor replacements have verified original backups.
All21 historical result rows remain. Cleanup reconciled207 previously removed
synthetic fixture paths/931892 bytes; no extra deletion was attempted. The
target-window screenshots verify feedback/live scheduling values; mmap itself
is independently verified by native status/logs and the UI test, not the cropped
viewport. A pointer-dependent extra scroll was safely refused when another app
obscured its point; no focus was stolen or alternate input attempted.

## Owner-authorized goal resume —17:52UTC

The owner replied **"yes. you dont have to ask."** to the request for explicit
goal resumption. This authorizes this continuation and routine work within the
existing task, not unrelated changes or a blanket safety bypass.

After read-only reconciliation confirmed the exact paused goal, no active source
execution/inbox and no successor fence, one native `/goal resume` was admitted
and dispatched. The same goal became active with its objective unchanged and
max50 retained. No extra prompt or manual fresh session was submitted.

Normal automatic handoff then created exactly one successor,
`ses_e39696704ffeIgbTB45ICiyxzC`, in `/home/brajam/oh-my-kali`, still using
`llamacpp/cybertiel-35b`/default. Its active goal has the identical objective hash;
the source goal was cleared by the normal transfer, not duplicated. The session
is running. The initial connected backend read showed loading; neither a healthy
goal state nor a loading snapshot alone is claimed as completed inference.

Preserve the native handoff's budget/ownership and completed project files. Do
not resend the resume, run the source, manually fork another job or perform a
reassurance load/restart. The existing repaired allocation and safety rules remain.
Receipts are the three append-only `owner-authorized-goal-resume-*.json` files
in the existing receipt directory.

**Live follow-up,17:53UTC:** the successor has an active goal, increased token
usage and a fresh completed assistant/native shell tool round trip. It remains
running. Native status confirms loaded/ready, effective mmap,131072 context,
`monitoring`/accepting requests and no error, with a request in flight. All24
installed modules match their source/descriptor hashes; saved guard revision is
unchanged. `owner-authorized-goal-resume-native.json` and
`owner-authorized-goal-resume-activity.json` preserve this evidence without raw
reasoning/prompts/tool inputs or outputs. This proves resumed work, not completion
of the NSFWBase project. No extra goal/prompt, model lifecycle operation, build,
benchmark, download or settings change was performed for reassurance.

Receipts: `D:\Codex\strata\model-setup\2026-11-10-file-backed-residency-v1`.
No model benchmark, dataset download, precision/context reduction, user-work
interruption, pagefile/thread tuning, commit/push/publication or CI run.

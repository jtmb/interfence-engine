# Proactive owned-model physical residency —2026-11-10

> **Later recovery correction:** another run stopped at131.56MB available RAM,
> already at the1GiB budget minimum, after491 adjustments. Recovery was treating
> reclaimed model RAM as spare capacity. The
> [refill-accounting follow-up](2026-11-10-residency-recovery-accounting.md) is
> installed; it does not establish sustained stability or lower private commitment.

> **Final outcome:** the actuator is installed and its physical working-set
> operation is observed, but the same-job retry failed during loading on a
> separate commit-headroom limit. Full memory/job stability is **not passed**.
> The goal was then replaced/manually stopped in another client; that boundary
> was preserved without another resume or lifecycle action.

## Renewed failure, not durable acceptance

The owner supplied a screenshot of the resumed NSFWBase job stopping again after
about11m39s. The new original report contains2676 samples and confirms a real
physical-RAM floor violation: **95,903,744 bytes available versus200,000,000**.
The mapped allocation was active and native errors were absent. Near the stop,
available RAM fell from~1.2GB to~96MB in about a second while the model's working
set stayed~7.75GiB and private commitment~18.29GiB. These adapter/system readings
do not establish the owner of other allocations or prove a model memory leak.

Original report SHA256:
`40dacae0704b03576fa439c469a7bddc2adb53fe6ddc5d193832f2653acc4149`.
Exact process and telemetry/action retirement are confirmed and preserved. The
current job is `ses_e39696704ffeIgbTB45ICiyxzC`; the older source must not resume.
Earlier healthy snapshots and successful tool turns were real but did **not**
establish durable stability. The earlier claim of healthy resumption is qualified
by this later failure; do not replay the unchanged allocation or weaken the floor.

## Gap and new actuator

Read-only mmap avoids the unnecessary full private CPU-weight copy, but merely
permits Windows reclamation. Existing feedback only delayed **new** requests;
it did not actively bound physical residency during running inference. A200MB
scheduling margin cannot absorb the observed~1GB subsecond availability drop.

`physical_residency.py` adds a model-agnostic registry of reviewed physical
residency adapters. Compatible runtime metadata explicitly opts into
`windows-pageable-working-set-v1`; unsupported runtimes are not guessed, and
benchmarks cannot enter this path. There are no model-name/inventory-size branches.

The Windows adapter operates only on the exact, Job-owned model process using a
retained handle with QUERY_INFORMATION/SET_QUOTA. Identity and Job membership are
rechecked before every mutation. `SetProcessWorkingSetSizeEx` requests a hard
maximum for that process's **pageable working set**, with no hard minimum
reservation. `GetProcessWorkingSetSizeEx` verifies the effective maximum/flags.
This is not global cache flushing, pagefile tuning, process suspension or another
application's memory control. It covers all pageable pages of the backend, not
only file pages; it is not falsely attributed as a per-tensor cache.

Visible next-load controls:

- **Physical RAM headroom target:** default2GiB; zero disables this actuator.
  It is a proactive target, not a new admission/unload threshold or reserved RAM.
- **Smallest model pageable-residency budget:** default1GiB, minimum64MiB.
  This is the lower bound of a maximum budget, not an OS minimum reservation.
- Existing adaptive-residency enable, margin and settling controls still apply.

The controller reduces the maximum from measured working set/free RAM before the
emergency floor, raises it by at most128MiB per second during recovery, and
restores original OS limits only after abundant headroom settles. Actions and
verified limits are bounded in the report and shown through Memory guards' live
feedback message. Saved schemas gain additive defaults on read without rewriting
saved bytes or revisions. Saving remains next-load-only.

Emergency RAM/commit limits, native/hardware errors, fresh telemetry and exact
retirement remain authoritative **before** actuator actions. A failed native
control/readback is not reported as successful adaptation. GPU placement, model
bytes/precision, context131072, KV contents/precision, MTP, threads and sampling
are unchanged. No driver, pagefile or unrelated workload is changed.

## Tradeoffs and verification boundary

A working-set limit can increase mapped-file/private-page faults and latency.
It does **not** reduce private commitment, change GPU layers/context or guarantee
host availability against arbitrary concurrent allocations. Extreme pressure or
the configured minimum can still reach the unchanged emergency stop. No speed
upgrade, zero-ejection guarantee or full NSFWBase completion is claimed.

Focused CPU checks currently pass105 tests. The synthetic owned Windows child
verified a32MiB hard maximum: working set changed from107,008,000 to33,529,856
bytes, hashes of both read-only mapped data and private data remained identical,
private commitment did not grow materially, and original OS limits were restored.
This validates the OS mechanism, **not** live model stability.

## Installation and failed same-job acceptance

The full current runtime suite passed **247 checks with one deliberate ownership
skip (248 scheduled)**. Repository checks pass120 Python files,20 skills and22
PowerShell files. The separate28 historical frozen-declaration refusals remain
retained/unchanged; they were not waived or replayed to make this suite green.
No Rust source/app/native DLL change or rebuild was needed: Memory guards renders
the additional metadata-driven fields and live feedback.

The25-file `D:\Codex\strata\runtime\physical-residency-2026-11-10` source deployment
was activated only after the previous model's positive retirement and an idle,
unloaded controller boundary. Guard, settings and reviewed model metadata changed;
`physical_residency.py` was added. Original descriptor/README were backed up.
All158 other protected paths, original failures, profiles and saved guard revision
remain unchanged. One native goal resume targeted the same successor/goal/objective
with its budget preserved; no duplicate prompt or new session was submitted.

That attempt failed **before readiness**: commit headroom reached172,838,912 bytes,
below200,000,000, despite plenty of physical RAM. No native error is recorded and
retirement is confirmed. Original failed-attempt report SHA256:
`5ccf4a6cf83fd4c4078f738216a1ceebd547a140133d268090d71c5f8ac12f2a`.
Physical working-set control cannot reduce private commitment, so it must not be
presented as solving this additional allocation-capacity failure. No continued
tool work or15-minute ready/inference pass was achieved in this attempt.

## Later external control and separate live actuator evidence

Another client subsequently replaced the original goal and then stopped it.
Supported goal reads show a different goal ID with `Stopped by the user`. The
coordinator did not overwrite, restore, clear or resume that goal and did not
unload/restart a model found resident afterward. The older routine-resume approval
is not a blanket override for this newer manual stop or unrelated objective.

A separate later model load reached ready and retired normally. Its unchanged
report SHA256 is
`a30219f60b2a5cebb40c10c159329d34abf5a3f70f414900e4add0e1e92a4710`.
It records17 readback-verified physical-budget adjustments, ending at a
1,103,106,048-byte maximum and1,082,785,792-byte observed working set. This proves
the actuator operated on a real owned backend, but is not a matched memory gain,
long inference test or successful continuation of the stopped project.

The intended long observer exited on the stale prior `LoadRejected` while this
separate load was starting; its single snapshot is not a15-minute result. A
read-only report reader timed out at the shell boundary but later completed,
writing `new-commit-stop-analysis.json` for the separate normally retired run.
That original receipt is retained, not overwritten or relabelled.
`coordinator-commit-stop-analysis.json` identifies the actual failed resume and
explicitly reconciles both reports. No blind native retry followed either outcome.

Receipts: `D:\Codex\strata\model-setup\2026-11-10-physical-residency-v1`.
The previous file-backed receipts, all failures, profiles, native DLLs and job
writes remain protected. No commit, push, publication, CI, benchmark or download.

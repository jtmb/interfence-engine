# Interactive residency audit and repair — 2026-11-10

> The owner challenged the manual-capacity recommendation below. The
> [file-backed allocation follow-up](2026-11-10-file-backed-residency.md) identifies
> avoidable private CPU weight copies and supersedes the28–30GiB requirement.
> The original failure evidence/shared-growth/log fixes remain valid and preserved.

## Actual ejection cause

The owner requested an audit, safe runtime adjustment and resumption of the
existing NSFWBase job. Its actual successor is `ses_e3b15081effer3BKxGI4Xz4BwX`;
the named source had already handed off and must not be duplicated.

The model report and session provider error agree: `shared GPU growth hard limit`.
Our guard killed the model when adapter-wide shared usage grew290,426,880 bytes,
crossing268,435,456 bytes. This counter includes other applications and cannot
attribute a leak to the model. At the stop there were9,293,930,496 bytes physical
RAM,1,994,502,144 bytes commit headroom and1,241,120,768 bytes free dedicated VRAM.
No native or new hardware/System errors were observed. This was a guard-triggered
termination, not a demonstrated native crash.

Original private run: `2026-11-10_050458_292711_managed-cybertiel-UD-Q4_K_XL`;
report SHA256 `6116774634082ac27f641d622567d843b42025134258cabb6b74286d4fcab8ab`.
All4097 retained samples reproduce the original stop under the old policy; the
adaptive policy records shared-memory settling instead, with no emergency stop.
The old ring discarded the full baseline. The replay explicitly reconstructs only
the shared reference from saved abort usage minus saved delta, not an invented
full baseline. Original report bytes remain unchanged.

## Audit and corrections

- Interactive guarded use inherited benchmark-style shared-growth, dedicated-GPU
  reserve and paging aborts. Global performance signals could eject a healthy model.
- `run_guard.read_logs` also killed the process above8MiB of diagnostic logs.
  Long successful sessions could hit this instrumentation limit. Interactive logs
  are now observed incrementally with bounded reads/tail/summary storage. Original
  logs are not deleted/truncated; split native errors remain detectable.
- The controller's normal300-second idle unload is separate from this incident
  and skips busy/queued requests. Explicit unload, unknown ownership, backend exit,
  invalid telemetry and true native/hardware errors remain distinct lifecycle paths.

`residency_policy.py` learns a healthy shared-memory plateau only after measured
stability (default2 seconds,8MiB tolerance), never while actual headroom is low.
Sustained paging needs both input and output evidence; read faults alone do not
prove swapping. Low headroom/settling defers **new requests** for a bounded,
configurable wait (default30 seconds), without cancelling active inference or
unloading. Timeout returns a retriable busy response with the model still resident.
Recovery has hysteresis rather than oscillating request admission.

RAM/commit emergency cutoffs remain200,000,000 bytes. Native/hardware/telemetry,
exact ownership and retirement checks remain. Numeric GPU/shared settings are
preserved but act as feedback triggers in adaptive interactive mode; disabling
the explicit new mode restores strict GPU/paging stops. Benchmarks stay strict.
Model weights, precision, context, KV caches, placement, threads, sampling,
catalog/defaults and saved guard bytes are unchanged.

New fields are `adaptive_residency_enabled`, `pressure_headroom_margin_bytes`
(default200MB scheduling margin, not an unload limit), `pressure_settle_seconds`
and `pressure_wait_seconds`. Legacy files gain defaults on read without changing
their original bytes/revision. Native Memory guards displays the controls/live
feedback. After an emergency stop feedback explicitly says **not resident**.
New reports preserve the baseline separately from the sample ring.

**No hot GPU-layer/context resizing is implemented or claimed.** This backend has
no verified controller interface for it; actual adaptation is measured feedback
and request scheduling, not live weight/placement/precision changes. Genuine
exhaustion still needs intervention. A zero-crash guarantee would be dishonest.

## Same-job resume: attempted, blocked by real commit capacity

After tests and idle/unloaded activation, one owner-authorized resume was admitted
to the existing successor, same model/files: input `msg_1c519d7be0014EGMQvLtrKaZPq`.
No duplicate session or replayed writes. The model could **not** reach readiness:
loading reduced Windows commit headroom to67,268,608 bytes, below the unchanged
200MB emergency limit. The owned process retired safely. No resumed inference
response or tool work completed. This is a separate real allocation-capacity
failure, not the original shared-growth false ejection.

New preserved run: `2026-11-10_055610_956339_managed-cybertiel-UD-Q4_K_XL`;
report SHA256 `e8f67261addec25b72d50d97f117ec9c8d3e5d01ecfe41010ecce3872c6c6517`.
Initial commit headroom was~21.6GiB; a later unloaded sample was~22GiB. The previous
resident model reported~26GiB private commitment. Allow roughly28–30GiB available
Windows commit before another explicit attempt. **Owner action is needed to free
capacity.** Do not retry unchanged, reduce the200MB cutoff, change the pagefile or
close unrelated workloads. Job/source work remains preserved, not completed.

## Deployment and verification

Current23-file source:
`D:\Codex\strata\runtime\interactive-residency-final-2026-11-10`.
Previous modular/residency deployments, descriptors and installed app are retained.
Installed app SHA256:
`22f6ec074c4da3edb13bbe24deec525a836e0be0e430bef01c7889f09b3d60b0`.
Release/locked/offline native tests cover truthful feedback and existing modular UI.
Final verification: **227 CPU passes, one deliberate ownership-mutex skip (228
scheduled);21 Rust passes; repository116 Python files/20 skills/22 PowerShell
files passed**. The final activation also includes the truthful emergency-stop
feedback fix. Its connected/unloaded controller status is not a claim that commit
capacity or job readiness has been restored.

CPU tests cover exact incident replay, stable/unstable reference learning, live
action preservation, bounded waits without native send/unload, strict benchmarks,
emergency/hardware/stale telemetry, saved-byte preservation, >8MiB logs and split
native errors. Live startup exercised the feedback callback and emergency stop;
successful resumed-inference acceptance is **blocked, not passed**.

Private receipts: `D:\Codex\strata\model-setup\2026-11-10-residency-repair-v1`,
including incident replay, test logs, installation and resource-blocker evidence.
No dataset download, TPS benchmark, profile/default promotion, unrelated workload
change, commit/push/publication or CI execution.

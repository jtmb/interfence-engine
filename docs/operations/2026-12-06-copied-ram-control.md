# Ready-only RAM control for reviewed copied weights

The guard supports ready-only working-set control for explicitly reviewed
copied recipes. No profile is activated by this change. A normal
`--load-mode none` recipe without the capability runs as before.

A reviewed interactive recipe can declare `interactive_default: copied`,
allocation adapter `llamacpp-copied-weights-v1`, and physical residency adapter
`windows-pageable-working-set-ready-only-v1`. Preparation records the unchanged
argument list's fingerprint and requires one explicit `--load-mode none`.
Restoring the record checks the recipe before the backend's independent pinned
artifact, arguments, and environment verification. The copied adapter rejects
benchmark recipes.

The source-only CyberTiel identity `cpu16-u256-mtp3-t10-cache-copied-ram-v1`
opts in. It uses the same executable and arguments as
`cpu16-u256-mtp3-t10-cache-v1`, which still has no copied-control capability.
The new identity rechecks the full canonical plan before preparing the process
environment and at artifact verification. It rejects altered recipes even if
their argument fingerprint was recomputed. Benchmarks, dynamic expert fitting,
and nested native allocation or workspace adapters cannot use this identity.
The existing artifact, native runtime, ReBAR, and interactive guard checks still
apply. This identity has no installed catalog entry or live qualification.

Neither the pre-launch settling window nor the pre-resume controller attaches
for this capability. At the first successful native `/health` response,
the guard rechecks the exact process and private Job membership, then reads
the owned logs one more time within the existing per-file read limit. The
native loader's `(load_mode = none)` record confirms copy mode. The launch flag
and a generic `use_mmap = false` message do not.

With confirmation, attachment occurs before readiness is published; any cap
comes from a later guarded telemetry sample. Attachment and ownership errors
go through normal guarded retirement, outside the transient HTTP error handler.
Startup admission, emergency stops, and mapped-read classification are unchanged.

Without confirmation at readiness, the guard continues with its ordinary
safety checks and without a working-set cap. It neither delays readiness to
wait for more logs nor attaches later. The run report and live
`residency.physical_residency` feedback show `supported: false`,
`reason: native_copy_mode_unconfirmed`, the mode observed at readiness, and a
human-readable `unavailable_reason` for the Memory guards screen.

The controller uses the captured interactive settings and checks ownership
before changing Windows limits on the exact backend's pageable working set
(the process pages currently kept in physical RAM). It reads those limits back
and reuses the existing demand-aware recovery rules. Paging out copied pages
can increase pagefile traffic and latency. It leaves private commitment (memory
Windows must be able to back with RAM or the pagefile) in place and does not
reserve free RAM or move GPU weights. Offline tests do not establish live
pressure recovery or model performance.

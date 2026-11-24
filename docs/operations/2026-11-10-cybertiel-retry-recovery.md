# CyberTiel retry recovery without a manual reset — 2026-11-10

## Outcome

The owner hit a permanent "operator review" latch after a later Windows-service
error, despite the model having shut down cleanly. That unusable recovery path is
fixed. A new ordinary Load request can recover a verified, safely retired benign/
resource failure without a separate manual reset; no autonomous retry loop runs.
Actual unresolved errors replace the opaque operator-review message.

Real recovery through the normal controller endpoint reached ready in**22.407s**
and stayed ready for**45s**. It subsequently unloaded normally on the unchanged
**300-second idle timer**, with no retry latch and positive worker retirement.
Final controller is connected/idle/unloaded with no error. No generation or
benchmark request was sent, and the passing load was not repeated for reassurance.

The native banner fix is built and installed: successful external retry clears
stale guard notices, normal unload is labelled unloaded, and unrelated app errors
are not hidden. The loading overlay and configurable Memory guards remain installed.

## What actually stopped the previous load

The earlier overlay delivery's short25s/15.203s check was not sustained stability.
Afterward, System record193690 stopped that model: **Service Control Manager7023**,
level2. Read-only native event inspection identifies the unrelated **vgc** service
terminating with **incorrect function (`%%1`)**. No native model error or resource
violation was recorded, and engine/action/telemetry retirement all passed.

Only that exact reviewed service/event/error shape joins Volsnap25 as a retained
nonfatal interactive warning. Other service failures, hardware/driver/WHEA events,
unknown/malformed errors, native errors and invalid telemetry remain fatal.
No Windows service, game, driver or unrelated workload was stopped or reconfigured.
Benchmark/private9B event rules remain separate and strict.

All**1207 preserved telemetry samples** pass every other guard after the exact
event identity is verified; no original sample or report was rewritten.

## Recovery contract

On a new load request, CyberTiel's recovery path requires:

- A matching stopped marker/model and contained, unchanged original report.
- Matching original process ownership and positive engine/action/telemetry retirement.
- No live original process, competing model, unknown listener or ownership conflict.
- A known resource/timing stop or only the exact reviewed nonfatal events; no native,
  hardware/unknown error or incompatible telemetry error.
- For older SCM summaries, the exact Windows event record is re-read and compared
  before adding the reviewed service identity to a separate recovery receipt.

The original marker is archived byte-for-byte as `admission-retired-on-retry.json`
beside its unchanged report. `admission-retry-review.json` records hashes and
observed event evidence. Fresh admission/preflight still runs normally afterward.
The recovery helper itself never spawns a process; interrupted/hardware/unknown/
benchmark markers cannot use it. The unrelated historical Qwen admission stays intact.

Original report SHA256:
`adb6646351dace295373dfbfbd95655db4952b048015f567525eb8a5c6546532`.
Original/archived marker SHA256:
`476bce404fc68abfd332433ec2c48dd064bc15b5fdbd5f59c45c91bc0f98d1d7`.

## Activation and checks

Final17-file source deployment:
`D:\Codex\strata\runtime\cybertiel-retry-recovery-final-2026-11-10`.
Three modules changed relative to the preceding overlay delivery: allocation guard,
managed lifecycle, and settings fixed-check description. The final small lifecycle
correction prevents a normal successful idle unload from acquiring a synthetic
failure reason. Activation used the owned launcher only at idle/unloaded boundaries.

- **194 CPU tests passed, one deliberate ownership skip (195 scheduled)**.
- **14 Rust tests passed**, release/locked/offline with existing D:-scoped dependencies.
- Repository checks passed**108 Python files,20 skills,22 PowerShell files**.
- The real recovery load archived the exact old marker, preserved its report,
  admitted a different owned process, and kept the inference count unchanged.
- Normal idle unload retired all workers and removed its new live admission;
  it is not another guard failure or permanent lockout.
- Catalog/default, seven advertised profiles, saved RAM/commit/GPU limits,
  startup preferences, credentials, model assets and other admission fences remain
  unchanged. No precision/context/cache, CPU placement/thread, driver/pagefile or
  benchmark-policy change was made.

Installed app SHA256:
`f076be27527f9d1a331b66ff529803e138e125413c1ffc2afb239d42753edbe4`.
Previous app SHA256:
`d6150b226a2d4efbe178ac5416b9b6d9d2705f8ab8ce317f556ce62faf81d449`.
The first graceful app-close request did not exit; only the exact repair-launched
UI was restarted at an idle boundary, with its previous executable/preferences
preserved. The controller/model were not terminated by that UI replacement.
The app was reopened with `--no-startup-load`; no saved startup preference changed.

Private evidence/rollback:
`D:\Codex\strata\model-setup\2026-11-10-cybertiel-retry-recovery-v1`.
Includes original-stop review, functional recovery receipt, activation/preservation
hashes, final CPU/Rust checks and previous executable. The earlier failed focused
assertion and PowerShell stderr-redirection orchestration failure remain preserved;
the corrected final suites/build passed. No commits, pushes or publication.

Final native screenshot `retry-recovered-native.png` was inspected: CyberTiel is
selected, controller connected, zero active requests, ordinary Load enabled and
no operator-review/error banner. `final-verification.json` records source/app and
preservation hashes. Package-scoped Cargo cleanup was reviewed, but4,277,348 bytes
of reproducible package outputs were retained because nine same-user processes
could not be inspected conclusively for active references. `cleanup-review.json`
records the exact protected targets; no fallback deletion or dependency cleanup ran.

This establishes the observed recovery load, clean idle retirement and tested
status/banner behavior, not generation correctness, arbitrary-load reliability,
occupied128K acceptance or a speed upgrade. Ornith correctness/120TPS research
and its protected evidence remain unchanged.

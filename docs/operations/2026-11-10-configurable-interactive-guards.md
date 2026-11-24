# Configurable interactive memory guards — 2026-11-10

## Delivered backend and native app

The owner reported the CyberTiel load rejection at controller8082, then explicitly
requested visible, configurable settings in the app. Interactive settings are now
persistent and controller-owned rather than hidden multi-GiB constants. The
running controller uses the repaired backend. The native Memory guards page was
subsequently **built, installed and visually inspected**, together with the
[loading overlay and separate Volsnap25 repair](2026-11-10-cybertiel-load-progress.md).
Current deployment is
`D:\Codex\strata\runtime\cybertiel-retry-recovery-final-2026-11-10`.
The [retry-recovery follow-up](2026-11-10-cybertiel-retry-recovery.md) removes the
manual reset for verified retired benign/resource stops without changing saved limits.
RAM/commit settings, catalog, profiles and defaults remain unchanged by that repair.

The initial delivery was blocked by disk capacity, not physical RAM/commit.
The existing build policy requires15GiB free on C: before a build. That admission
check observed13.8537GiB on C: and349.895GiB on D:. No Rust build, dependency
download, app replacement, cleanup of unrelated files or disk-policy bypass was
attempted. Final read-only verification subsequently found11.8929GiB free on C:.
The later admitted build observed31.14GiB free on C: and349.89GiB on D:; the
offline/locked release and13 Rust tests passed. Original binary/settings were
preserved before installation. The disk floor was not bypassed.

## Confirmed cause and repair

The original interactive physical cutoff was200,000,000 bytes, but commit still
used8GiB admission and5GiB early stop. The preserved failed CyberTiel load reports
8,242,606,080 available physical bytes and4,561,575,936 commit-headroom bytes at its
sampled minima, with a commit stop and positive engine/telemetry retirement.
Free physical RAM and available Windows commit are distinct; neither the owner's
observation nor a later telemetry sample changes that preserved evidence.

The new defaults are **200 MB decimal for physical RAM and commit**, independently
for load admission and live early stop. The selected managed CyberTiel profile
still inherits its1GiB dedicated VRAM reserve and existing shared-growth checks.
No model precision, cache/context, CPU placement, sampling, pagefile, benchmark
rule, public catalog/default, credentials or unrelated workload changed.

## Configuration contract

Authenticated same-origin controller endpoints:

- `GET /v1/guard-settings`: saved values, field labels/types/ranges, revision,
  validation error, storage/scope, fixed checks and captured last-load guard.
- `POST /v1/guard-settings`: exact `values` and matching `revision`. Atomic
  persistence, stale-revision409, invalid-value400 and active-operation503.
  Never loads/unloads/restarts a model; loaded models retain their captured limits.

Settings live in`D:\Codex\strata\runtime\interactive-guard-settings.json`.
They apply only to managed **interactive llama.cpp** loads, including native
OpenCode requests. Bounded benchmark and private9B screen paths cannot receive
the interactive override. Strata/LM Studio/unmanaged profiles are not changed.

Editable fields:

- Physical RAM admission and stop thresholds; commit admission and stop thresholds.
- Dedicated GPU reserve, or inherit the selected profile's existing value.
- Enable shared-GPU-growth limits, or inherit the selected profile's policy.
- Immediate/sustained shared-growth thresholds and sustained duration.
- Enable/disable the sustained-paging-pressure check.

Byte thresholds use integer bytes on the API and decimal MB in the installed UI.
Zero explicitly disables RAM/commit/dedicated-reserve thresholds. Shared-growth
thresholds remain positive; disabling that check uses its explicit switch.
Admission must be at least the corresponding stop threshold. Unknown fields,
booleans-as-byte-counts, invalid/null/nonfinite values and inconsistent thresholds
are rejected. Corrupt persisted settings prevent loading but can be explicitly
repaired through the app/API with their current revision.

Telemetry validity, hardware-error checks, queue/ownership/exact retirement remain
mandatory. The installed page also shows the fixed paging criteria and90-second
startup timeout, the values captured by the last load, and unsaved/next-load state.
RAM/commit/GPU rejection details now include the setting key, observed amount and
configured limit. No hidden8/5GiB commit reserve remains on the production
interactive path.

## Initial backend activation and evidence

The controller was authenticated, idle/unloaded, with no backend19082 listener.
The owned launcher stopped/restarted only that controller, preserving CyberTiel
selection. The initial descriptor selected:
`D:\Codex\strata\runtime\interactive-memory-200mb-2026-11-10`.
Four deployed modules changed (`guarded_qwen_backend.py`,
`qwen36_allocation_guard.py`, `model_controller.py`, `routing_backend.py`), with
one added`interactive_guard_settings.py`; all17 deployed source hashes matched.
Prior descriptor/source remain intact for recovery at a stopped owned boundary.

Live authenticated API save/read-back confirmed the four200MB defaults and a
persisted revision. A **no-load** selected-profile construction confirmed effective
200MB admission/stop for both resources and unchanged GPU defaults. Seven
advertised profiles/catalog/default bytes are unchanged; the original failure
report SHA-256 remains
`88880ef1355eafc4bca7e4172c2212c882466e564c2a59837f04f926efda180d`.
Final state was unloaded, zero active requests, no model process/backend listener.

CPU suite:176 passed, one deliberate live-controller-ownership skip (177 scheduled).
After final settings/error-message edits, nine focused persistence/HTTP/routing
checks passed. Repository checks:104 Python files,20 skills,22 PowerShell files,
no failures. Cases exercise distinct admission/live thresholds, worker/foreground
propagation, exact/below-cutoff retirement, profile nonmutation, benchmark isolation,
explicit zero controls, revision conflicts, corrupt-file repair and authenticated
same-origin serialized saves. Temporary test fixtures used their existing scoped
cleanup; durable activation/rollback/failure records were retained.

Private receipts are under
`D:\Codex\strata\model-setup\2026-11-10-interactive-memory-policy`.
That initial backend-only stage sent no model load/inference/benchmark. The later
[native delivery](2026-11-10-cybertiel-load-progress.md) records the actual controls,
overlay and one changed CyberTiel load-only check: ready around25s,15.203s stable
afterward, zero generation requests, model left loaded. Final CPU suite188 passed/
one deliberate ownership skip (189 scheduled), repository108Python/20skills/22PS.
No model-quality or120TPS claim is made; Ornith correctness research remains open.

# Engine lifecycle controls - 2026-12-08

Card: `mxe9j5vj-2-zg1g1m` (Interfence Engine - Start, stop and monitor every
engine from the app).

Status: **offline slices only; no live acceptance**. No real Stop, Restart,
switch, log or memory proof exists, the official stop is unavailable, and no
installed or actual runtime claim is made. No runtime, install or evidence
acceptance is claimed. A final repository check on the working tree belongs
to general on stable files; none is claimed here.

Each item was measured independently; a pass in one does not qualify another.

## Current scope

### Reviewed broad Stop removal

- The broad Stop path was removed, and the removal was reviewed.

### Strict Stop service gate - 37 Python tests

- 37 Python tests passed.
- This gate was strict and came before the later DTO expansion.

### Standalone Rust and PowerShell fixture - 25

- 25 tests passed in the standalone Rust and PowerShell fixture.

### Newest accepted offline package - Restart and RAM-display source

- Independently ACCEPTED, from the reviewed Restart and RAM-display source.
- Receipt: `artifacts/checks/2026-12-08_restart-ram_build-only.log`
  (lines 55–56 and 314–338).
- Child and wrapper exit 0; 7 files.
- EXE `92222c2e…79aa0` (truncated as recorded).
- Source, copied and embedded helper bytes match.
- Existing app EXEs unchanged.
- Temp removed: 451134706 logical bytes.
- Offline `delivery_check` ok.
- Reuses the 146-test filtered release receipt and the post-Restart static
  receipts; no new unit or runtime test was run.
- The Python status producer is not packaged.
- No deployment, native live or screenshot proof; no card acceptance.

### Offline Restart - 146 passed, 1 real-loopback filtered, exit 0

- Evidence: `artifacts/temp/cargo-test-release-engines-restart-phase-20261208.log`.
- The Restart phase was accepted offline: 146 passed, 1 real-loopback test
  filtered, exit 0.
- The exact already-unloaded controller is confirmed separately.
- Listener identity is trusted live proof from PID, start time, image, argv
  and catalog - not from process name or port.
- After Serve, peers are rechecked, and a replacement rejects the initial
  model.
- The status is an observed-only phrase: no attribution, reservation or
  memory proof.
- These 146 tests are distinct from the 125 build/package tests, the 131
  native release tests and the 812 CPU tests.
- No deployment, live or acceptance claim is made.

### Offline backend working-set - reviewed 48, native release 131 exit 0

- The offline backend working-set was reviewed at 48.
- The native release run exited 0 with 131 tests.
- One last backend sample expires <=1s.
- Never read this as the controller supervisor total, VRAM or released RAM.

### CPU unit suite - 812 run, 33 skipped, exit 0

- Evidence: `artifacts/checks/2026-12-08_085554_cpu-unit-suite-full-rerun.log`
  (lines 139–164 and 279).
- 812 run, 33 skipped, exit 0.
- Static exit 0 on 102 stable scoped inputs.
- This supersedes the earlier `794` moving-checkout run for that scope.

### Verified offline integrated package

- Evidence:
  `artifacts/checks/2026-12-08_mxe9j1el-integrated_build-only.log` and
  `artifacts/checks/2026-12-08_mxe9j1el-integrated_repository-check.log`.
- `CHILD_EXIT_STATUS=0`.
- Package identity `e412dc0a…8ab38` (truncated as recorded).
- Helper bytes matched; named inputs unchanged.
- The existing installed/package is unchanged: the package was verified
  offline only.
- Cleanup: 450,880,845 bytes.

## Current limits and boundaries

- No real Stop, Restart, switch, log or memory proof exists.
- The official stop is unavailable; HTTP unload is not supervisor shutdown,
  and legacy processes are not adopted or stopped by name or port.
- Restart is covered only offline (146 passed, 1 filtered, exit 0); no live
  Restart is covered by the working-set or the CPU result.
- The current log was not read, because of request echo and ownership.
- The backend working-set display was reviewed and accepted offline; actual installed RAM observation and memory release are still not verified.
- No installed or actual runtime claim is made.
- The earlier `794` moving-checkout run remains a limited observation only;
  it is superseded for its scope by the 812-run CPU result, not a final check
  and not acceptance.
- An unrelated benchmark rewrite is stable but not approved.

## Prospective checklist for authorized live validation (not executed)

**Status: prospective only - not evidence, not acceptance and not authority.**
Nothing in this section has been probed, launched, installed, captured or
measured. An install, a model load, an engine start, a UI capture or any
controller action still needs its own explicit owner approval, an authorized
idle boundary and rollback evidence. A pass in one item never qualifies
another. This checklist alone grants no permission to act.

### Entry: owned idle and preserved workload

- [ ] Before any install or restart, verify the current owned idle boundary.
  Preserve every unrelated app, window, job and service; no existing window is
  closed, moved or reused for a capture. (`AGENTS.md`, "Standing owner
  decisions"; `docs/benchmarks/protocol.md`, "Admission and commands",
  lines 21-31.)
- [ ] Confirm no benchmark or dataset job is active or queued, and do not
  substitute this validation for a matched benchmark. One live observation is
  not a speed result. (`docs/benchmarks/protocol.md`, "Evidence needed for each
  answer"; `AGENTS.md`, "Benchmark acceptance".)
- [ ] Record the guards as unchanged from their saved values and confirm fresh
  admission headroom; never lower a guard to make a step pass.
  (`scripts/runtime/interactive_guard_settings.py`;
  `scripts/runtime/qwen36_allocation_guard.py`, `fresh_host_headroom` and
  `check(..., admission=True)`.)

### Endpoints, listeners and exact ownership

- [ ] Inventory the known endpoints as applicable: shared controller
  `192.168.0.13:8082`, private backend `127.0.0.1:19082`, official engine
  `127.0.0.1:8083`, and any configured additional listener. These are the app's
  fixed identities (`scripts/runtime/interfence-engine/src/engines_ui.rs:483-488`;
  the controller URL is built in `scripts/runtime/interfence-engine/src/main.rs:52-56`).
- [ ] Never treat a dated endpoint or PID as idle evidence. Only a current
  observation counts.
- [ ] Read ownership from the real OS listener table: an exact IPv4 bind with an
  owner PID. A wildcard, IPv6, competing or missing listener is ambiguous, not
  owned (`scripts/runtime/interfence-engine/src/engine_ownership.rs:604-638`,
  `ListenerObservation`).
- [ ] Distinguish a positive connection refusal from a timeout or unknown. Only
  a real refusal proves nothing is listening; a timeout or any answer is not
  absence (`engine_ownership.rs`, same section;
  `scripts/runtime/interfence-engine/src/official.rs:742-764`;
  `docs/operations/2026-12-08-qwen4-stopped-inventory.md`, "Source change").
- [ ] Read a fresh, redacted owner identity: exact PID, creation time, image,
  argv, catalog binding and the associated processes. Record no API key, token,
  raw receipt, full command-line dump or environment
  (`scripts/runtime/interfence-engine/src/controller_stop_ui.rs:87-135`;
  `engine_ownership.rs`, process identity).

### Controller status and retirement gate

- [ ] Require a fresh authenticated controller status with the exact fields and
  `strict_retirement` as the integer `1` - not a string, float or boolean
  (`scripts/runtime/model_controller.py:532-575`;
  `scripts/runtime/interfence-engine/src/controller_stop_ui.rs:8-14`,
  `status_witness`; `scripts/checks/test_model_controller.py:521-528`).
- [ ] Require no active request or queue, no transition, no retirement in
  progress and zero in-flight work. A missing field is unknown, not idle
  (`controller_stop_ui.rs:8-14,137-160`; the strict-retirement refusal tests in
  `test_model_controller.py`).
- [ ] Require no benchmark or dataset job (`test_model_controller.py`,
  `test_strict_retirement_refuses_transition_and_benchmark_work` and
  `test_dataset_setup_cannot_start_during_strict_retirement`).

### Restart: unloaded only, then guarded Serve

- [ ] Offer Restart only for an already unloaded controller. It never loads a
  model and never switches engines
  (`scripts/runtime/interfence-engine/src/controller_stop_ui.rs:1234-1253`).
- [ ] Observe the exact Stop outcome and each port separately: controller `8082`
  absent, peers `19082` and `8083` positively refused
  (`controller_stop_ui.rs:1112-1130`; `engine_ownership.rs:604-638`).
- [ ] Use only the guarded unloaded Serve path (`controller_stop_ui.rs:1016,1126`;
  `scripts/runtime/interfence-engine/src/main.rs:89-98`).
- [ ] After Serve, re-read the exact new owner identity, confirm the replacement
  has no initial model and recheck the peers. The observation does not attribute
  a concurrent launch to this action, and it reserves no port
  (`controller_stop_ui.rs:30-37,1127-1131`; `engine_ownership.rs:331-395`,
  post-Serve replacement proof).

### Qwen4 official engine (separate authorization)

- [ ] Inventory configured Qwen4 models independently of the endpoint: a
  stopped endpoint keeps installed rows visible, and discovery reads files only
  (`scripts/runtime/interfence-engine/src/official.rs`, `inventory()` and
  `installed_from()`; `docs/operations/2026-12-08-qwen4-stopped-inventory.md`).
  Candidate paths and hashes are not named here because that audit is pending.
- [ ] Confirm `Stopped` to `Loaded` separately, with the exact launcher and
  configuration binding verified before and after the spawn (`official.rs`,
  `launcher_config()` and `verify_launch_target()`; same inventory document).
- [ ] Do not use an automatic unload. The official engine is never stopped or
  unloaded automatically; a refusal names the reason and touches nothing
  (`official.rs:742-764`; `docs/operations/2026-12-08-qwen4-stopped-inventory.md`,
  "Final offline acceptance evidence").
- [ ] If a native app launch is separately authorized, use `--no-startup-load`
  so no startup model load is triggered
  (`scripts/runtime/interfence-engine/src/main.rs:266`).

### Captures, working set and memory

- [ ] Capture before and after states and leave every existing window open.
  Monitoring reads status only and does not load a model
  (`scripts/runtime/interfence-engine/src/main.rs:52-67,89`;
  `scripts/runtime/model_controller.py:532-575`; `AGENTS.md`, "Standing owner
  decisions").
- [ ] Report the backend working set only from the last verified sample, which
  expires at one second (`MAX_AGE = 1.0`). It is the backend process scope, not
  the controller supervisor total, VRAM or released RAM
  (`scripts/runtime/guarded_qwen_backend.py:1397-1453`;
  `scripts/runtime/qwen36_allocation_guard.py:86`;
  `controller_stop_ui.rs:56-58`;
  `scripts/runtime/interfence-engine/src/engines_ui.rs:13-17`).
- [ ] Report real RAM release and VRAM release separately, each only when
  measured. A stopped process or a closed port proves neither
  (`controller_stop_ui.rs:56-58`; `docs/benchmarks/protocol.md`, "Evidence
  needed for each answer").

### Typed sampler (separately pinned opt-in profile)

- [ ] Use only a separately pinned, opt-in, conservative test profile. No
  installed declaration exists yet and none is claimed
  (`docs/operations/2026-12-08-model-profile-editor.md`, "Accepted: typed
  sampler UI" and "Current status";
  `scripts/runtime/interfence-engine/src/profile_editor.rs:129-186`).
- [ ] In order: preview and inspect authorization -> save for the next load ->
  explicit load -> safe unload -> exact SHA revert -> confirm refresh and the
  next load. Stop on any mismatch
  (`docs/operations/2026-12-08-model-profile-editor.md`, "Live-owner
  dependencies"; `profile_editor.rs`).

### Official Stop boundary

- [ ] Official Stop remains unavailable. Never substitute an HTTP unload or a
  process-name stop for it. The `/v1/unload` route is model control, not
  supervisor shutdown, and no process is stopped by name, port or legacy route
  (`scripts/runtime/interfence-engine/src/ui.rs:137-140,180,238`;
  `official.rs:742-764`;
  `scripts/runtime/interfence-engine/src/engines_ui.rs:1-9`;
  `scripts/runtime/model_controller.py`, control route).

### Closing evidence

- [ ] Record this section as unexecuted unless every item has its own dated
  observation, approval reference and rollback evidence. This checklist alone
  authorizes nothing and is never matched-benchmark evidence.

## Prospective rollback boundary (not executed)

**Status: prospective only - no capture, approval or action exists; an offline
capture/restore script is prepared (2026-12-14 follow-up below).** No
installed-equality claim is made.

- A whole-root restore is not byte-exact or selective. `restore_strata.py`
  copies snapshot runtime modules, rewrites JSON (`models.json`, profiles,
  model-setup and launch config) with the target root substituted, rewrites the
  controller descriptor's `directory`, and copies launchers from the working
  tree after text rewriting
  (`scripts/runtime/restore_strata.py:142-165,169-179`). It does not restore
  the installed app.
- The controller descriptor is authoritative when present: it is read, its
  directory must resolve inside the runtime with the expected owner, and every
  listed module digest plus the entrypoint is rechecked; any mismatch refuses
  (`scripts/runtime/start_runtime.py:9-20`). Only an absent descriptor falls
  back to the sibling `model_controller.py` (`:8`).
- A future rollback requires capturing exact bytes, path, SHA-256, size and
  present-or-absent state for every file in the actual write set: the actual
  descriptor, the modules and module set it references, the executed helper,
  launcher and sibling, and the app files.
- Preserve the catalog, default and profile pins, guards and protected state.
  Capture no credential bytes.
- Exploratory uncertainty corrected: the earlier eleven differing modules were
  working repository source compared with the snapshot, not live bytes; the
  bundle `MANIFEST.json` currently reads back present, while the accepted prior
  app EXE was removed.
- No such capture, rollback script, live approval or action was performed
  here.

### Official Qwen4 stopped-to-loaded trial - pre-change rollback evidence (prospective, not captured)

**Status: prospective only - no capture, backup, approval or action exists
(an offline selective write-set tool and cleanup proposal exist as of
2026-12-14 below), and no fresh idle is claimed.** This is the exact fail-closed evidence a
narrowly scoped official Qwen4 `Stopped` -> `Loaded` startup trial needs
before any change. Exact installed paths beyond the cited records are
UNKNOWN until capture.

**Minimized scope.** One official-engine start at `127.0.0.1:8083` through the
app's official path. Current `official.rs:776-805` verifies the launcher and
configuration binding before the spawn (`verify_plan`, `verify_launch_target`)
and then waits for the model to report Loaded (`wait_loaded`). That wait does
not verify ownership: Loaded is a model-serving observation, never proof of
the owning process identity or of the post-spawn binding. Exact post-spawn
binding and owned-identity verification is prospective and UNMET
(`docs/operations/2026-12-08-qwen4-stopped-inventory.md`, "Source change").
Refuse if any of these would be touched: the controller or its
descriptor/module set, saved profile/settings/schema/sampler state, the
private backend peer at `19082`, an engine switch, a benchmark or dataset job,
or a Stop/Restart trial. The shared controller at `192.168.0.13:8082` stays
untouched (`AGENTS.md`, "Standing owner decisions").

**Initial identities and guards (observed, never asserted).**

- Positively refused `8083` from the real OS listener table: only a real
  connection refusal proves absence; a timeout, HTTP answer or auth rejection
  is `Occupied`/`Unknown` and refuses the start (`official.rs`, `probe_at()`;
  `engine_ownership.rs:604-638`; qwen4-stopped-inventory, "Source change" and
  "Not claimed").
- Fresh authenticated controller status with `strict_retirement` as the
  integer `1`, no active request or queue, no transition or retirement in
  progress and no benchmark or dataset work (`model_controller.py:532-575`;
  `controller_stop_ui.rs:8-14`; the strict-retirement tests in
  `test_model_controller.py`).
- Exact redacted owner identity for every relevant process: PID, creation
  time, image, argv, catalog binding and associated processes; no API key,
  token, receipt, full command-line dump or environment
  (`controller_stop_ui.rs:87-135`).
- Memory guards unchanged from their saved values with fresh admission
  headroom; never lowered for the trial (`interactive_guard_settings.py`;
  `qwen36_allocation_guard.py`).
- Queue, listener and process identities are recorded before and after; a
  dated endpoint or PID is never idle evidence.

**Write-set inventory (captured at execution time).** The justified write set
is UNKNOWN and nothing is pre-approved. Capture and backup apply only to
paths the trial is separately justified to write; a path outside that set is
refused, never merely backed up and allowed. For every justified target,
record: absolute canonical path under the owned root `D:\Codex\strata` (or
the repository `artifacts/` root for disposable output); ownership,
containment and non-reparse/canonical-path/ancestry link check with the
ownership marker; prior state present-or-absent; size; SHA-256; a private
verified byte backup; and a per-target restore. A backup is a byte copy
stored outside the repository in a private location (UNKNOWN until chosen),
rehashed and compared after copying. Restore is per target: copy the exact
prior bytes back, or remove the exact created path when it was absent. A
full-root restore is never used (`restore_strata.py:142-165,169-179`; the
rollback boundary above).

- Justified runtime/generated targets, exact set UNKNOWN: possibly the
  generated launcher in `candidate-*\control`, the exact
  `candidate-*\control\strata-*.json` configuration it binds, and a lock,
  lease, pid or serve-leaf file. The known installed pair is cited, not
  re-confirmed: `candidate-0.1.75.2`, model `qwen4-35b-a3b-compact`,
  component `strata-q4-lite`, port 8083, context 131072; its Python
  executable lives in `candidate-0.1.52` (qwen4-stopped-inventory,
  "Read-only installed pair check"). No exact file name, hash or backup is
  invented here.
- Refused, not backed up and allowed: any controller descriptor or module
  creation/rewrite, any catalog or `models.json` creation/rewrite, and any
  saved profile, settings, schema or sampler declaration write. These are
  outside startup-only scope and refuse the trial.
- Logs are append-only and private: record path and before/after size only;
  never read request or log text, and never truncate, rewrite or restore a
  log. If a log or other unrollbackable write has no safe log/cleanup policy,
  refuse the trial.

**Refuse (fail-closed) when:** any write falls outside the justified set,
including any controller descriptor or module creation/rewrite, any catalog
or `models.json` creation/rewrite, and any saved profile, settings, schema or
sampler declaration write; any target's prior bytes, backup or restore cannot
be verified; a target is outside the owned root or is a reparse/ambiguous
path; a log write has no safe policy; initial identities or guards are not
fresh; or the cleanup path below is absent.

**Final identities after success or partial start.** Re-read the same fields:
the exact new PID, creation time, image, argv and catalog binding; the exact
IPv4 `8083` listener owner; the served model identity; queue state; controller
status; and guards. This exact post-spawn binding and owned-identity
verification is prospective and UNMET in the current record; a Loaded answer
is never accepted as ownership evidence. A partial start records every
spawned process that did not become the listener. No concurrent launch is
attributed to this action.

**Owner-scoped shutdown/retirement.** Official app Stop is unavailable, and
an HTTP unload or a process-name/port stop is never a substitute:
`/v1/unload` is model control, not supervisor shutdown
(`ui.rs:137-140,180,238`; `official.rs:742-764`; `engines_ui.rs:1-9`;
`model_controller.py`, control route). The strict controller retirement route
(`/v1/retire` with exactly `strict: true` and an owner receipt, served by
`retire_strict` under one immediate maintenance lease) retires the
controller/backend; it is not a demonstrated cleanup for the official-engine
process (`model_controller.py`; `test_model_controller.py`). The trial needs
an exact owner-scoped stop that proves instance identity before terminating,
covers the official engine's children and queue, and is verified by positive
refusal at `8083` plus absence of the exact process identity.

**Non-runnable under current records:** no owned cleanup path for the
official engine is demonstrated. Until one is separately demonstrated and
authorized, the stopped-to-loaded trial is NON-RUNNABLE.

**Post-rollback verification.** Per target: exact SHA-256 and size equality
with the captured prior bytes, or exact absence when it was absent; created
paths removed; containment and ownership rechecked. Identity: `8083`
positively refused, no leftover child, the `8082`/`19082` identities
unchanged, queue empty and guards unchanged. Logs stay append-only with their
sizes recorded and no content readback.

**Unknowns, marked:** the exact installed write set beyond the cited pair;
exact log paths; the private backup location; whether the official start path
writes anything beyond logs; the owner-scoped stop implementation; and
whether a fresh idle boundary exists at execution time. None is filled here.

### Official Qwen4 startup offline app package - 2026-12-09 follow-up (offline only)

Dated follow-up to the prospective trial above. It records an offline package
build and retention only; it executes no trial step and changes no item in that
checklist.

- Evidence: `artifacts/checks/2026-12-09_qwen4-startup-offline-app.log`
  (lines 302–369) and the retained package manifest
  `artifacts/checks/2026-12-09_qwen4-startup-offline-app/SHA256SUMS`
  (`MANIFEST_SHA256
  002E842D7A4A9D801768FE0D7E9C804F8B08248F382BEAFB3EC3062D058D79C4`,
  610 bytes; `MANIFEST_FINGERPRINT
  002e842d7a4a9d801768fe0d7e9c804f8b08248f382beafb3ec3062d058d79c4`).
- Exact package fingerprint:
  `8069d727b092d59a2d2de2d0287ca5abdfb2ae147cd1d00771149f2b1fb0a94c`,
  the SHA-256 of the sorted "path sha256 size" rows (log lines 322–329).
- EXE `E2E84EF7F4D86CF49148A23E090C4D64813F2EF4525836E5667DB8E6C69D9F9E`
  (8,139,264 bytes). Six of the seven prior receipt members are byte-identical;
  the EXE differs from the prior accepted `92222C2E…9AA0` even though all 25
  reviewed source inputs match. `EXE_REPRODUCIBLE=False`: byte reproducibility
  is not claimed, no equivalence is claimed, and the new executable's identity
  needs its own independent review (log lines 313–316, 353–359).
- All 25 reviewed inputs matched their pins before and after the build, and all
  8 local checkout app files were byte-identical to their pre-build snapshot;
  `app/` was not replaced. Child, wrapper and retention exits are 0, with
  `RETENTION_OK=True` (log lines 302–308, 325–326, 331–343).
- Reused receipts only: the 146-pass release run (1 filtered, exit 0) and the
  static repository check (exit 0) were read back, not rerun; no unit, static
  or runtime test was rerun for this package (log lines 345–351).
- Cleanup: 1,332 scratch files, 451,232,091 logical bytes removed; the target
  is absent and cleanup exited 0 (log lines 365–369).
- Reviewer GPT-6 Sol ACCEPT covers the exact offline build retention only.

This supersedes only the earlier missing-package observation: the prior
accepted EXE had been removed with its temp target (see "App package and
helper" above; gap lines 49 and 91). The prior inventory record is immutable
and is not edited. The package is retained under `artifacts/checks` only;
nothing was installed, launched or activated, and no controller, bundle or
live certification is made. The stopped-to-loaded trial above remains
NON-RUNNABLE pending official pins, post-spawn owned-identity verification, an
owned cleanup path and rollback evidence, among the other unknowns recorded
there.

### Official Qwen4 startup - offline dependency trace and installed-verification boundary (2026-12-09, reviewer pending)

Follow-up for the existing engine/Qwen4 cards. This subsection records an
offline source and record trace only: it reads no installed path, launches
nothing, and claims no live, cleanup or card acceptance. Reviewer pending.
Prepared with SubQ Savant 1.4 Free (`opencode-go/subq-savant-1.4-free`).

**App source trace (offline).** `scripts/runtime/interfence-engine/src/official.rs`:

- `:278–298` (`launcher_in`) collects every `candidate-*\control\run-qwen4*.bat`
  as a `(candidate name, path)` pair, sorts the pairs lexicographically and
  takes the last. The comment says "Newest", but this is string order over the
  candidate directory name, not a semantic version comparison, so a
  lexicographically larger older candidate can win. It is not a newest-version
  guarantee.
- `:338–456` (`parse_server_launch`, `launcher_config`) authenticates the chosen
  BAT as text: exactly one server launch, absolute `python.exe` and
  `serve\server.py` arguments that are owned non-reparse regular files under the
  runtime root, complete option pairs limited to `--engine`, `--config` and
  `--port`, engine exactly `strata`, port exactly 8083 and an absolute
  `--config`. Other lines must be one of the recognized forms (`@echo off`,
  `title`, `cd /d <path>`, one `if errorlevel 1 pause`, `rem`/`::` comments); a
  `--config` on such a line is never the binding. `cd /d` is not inert: it is an
  allowed executable line that changes the working directory, and
  `official.rs:439–448` accepts it with exactly three tokens without validating
  the path's ownership. Batch metacharacters, repeated options and multiple
  launches are refused. The parser itself executes nothing.
- `:482–622` (`installed_from`, `verify_launch_target`) discovers
  `candidate-*\control\strata-*.json` and accepts a config only when its `exe` is
  exactly `component:strata-q4-lite/strata-q4-lite` and its `port` is 8083,
  with a non-empty `model_name` and `--model`; it reads `--max-ctx` (0 when
  absent) and marks the config startable only when the sorted BAT binds that
  exact path. A config bound by a different BAT is listed but not startable.
  The final pre-spawn check re-reads the exact config and launcher, rechecks
  ownership, exe, port, model name, model argument and binding, and refuses on
  any change.
- `:776–806` (`start_plan`, `wait_loaded`) runs that check, then a fresh 8083
  probe: only a positive refusal proceeds to spawn; an already-live same model
  returns already-running, and every other answer refuses. It spawns hidden
  `cmd.exe /c <BAT>` with `Command.current_dir` set to the BAT's parent and
  stdin, stdout and stderr all null, and does not retain the child handle. That
  initial directory is not the final effective cwd: a `cd /d` line in the BAT
  can change it before `serve/server.py` starts.
  `wait_loaded` polls for up to 180 s until the endpoint reports the exact model
  Loaded. Loaded is a serving observation only: there is no post-spawn
  process-identity, listener-owner or binding re-check, and no rollback or
  cleanup.

**Retained offline pins (previous, not fresh).** The exact package identities in
the Qwen4 startup offline app package follow-up above remain the reference; they
were independently accepted for the exact offline build retention only. From
`artifacts/checks/2026-12-09_qwen4-startup-offline-app/SHA256SUMS` and log
lines 310–343:

- EXE `E2E84EF7F4D86CF49148A23E090C4D64813F2EF4525836E5667DB8E6C69D9F9E`,
  8,139,264 bytes.
- Manifest `002E842D7A4A9D801768FE0D7E9C804F8B08248F382BEAFB3EC3062D058D79C4`,
  610 bytes.
- Optional package fingerprint
  `8069d727b092d59a2d2de2d0287ca5abdfb2ae147cd1d00771149f2b1fb0a94c`, the
  SHA-256 of the sorted "path sha256 size" rows (log `:322–329`).

The manifest is the exact member list; no member count or byte total is
restated here. These values are quoted, not rehashed. The EXE is not
byte-reproducible, so they claim no equivalence, and the EXE identity still
needs its own independent review (log `:313–316`, `:353–359`).

The EXE identity above is old bytes relative to the corrected working source
recorded later in this section; it is kept intact and the retained package is
unchanged.

**Historical official inputs (names and reviewed fields only).**

- `candidate-0.1.75.2` control holds `run-qwen4-35b-a3b-compact.bat` and
  `strata-qwen4-35b-a3b-compact.json`
  (`docs/operations/2026-12-06-qwen4-official-engine.md:43–45,103–113`;
  `docs/operations/2026-12-08-qwen4-stopped-inventory.md:169–182`). The BAT
  historically ran `serve/server.py --engine strata --config
  strata-qwen4-35b-a3b-compact.json --port 8083` with the historical `0.1.52`
  interpreter bundle - a candidate bundle label, not a Python language version;
  its executable lives in `candidate-0.1.52` (stopped record `:175–178`) - and
  the config recorded context 131072, int8 KV, MTP auto, effort high, thinking
  on, Loop off, vision and port 8083 (official history `:22–45,103–113`).
- The serving chain was historically `serve/server.py` through `strata.exe` to
  the signed `q4_lite 0.1.75.1` HIP/RDNA3 component, with four model assets
  under `F:\Strata-data\strata\qwen4-35b-a3b\`:
  `Qwen4-35B-A3B-Compact.strata` (~10.7 GiB),
  `Qwen4-35B-A3B-PLE-Q4.gguf` (~10.73 GiB),
  `Qwen4-35B-A3B-Vision.strata` (~0.83 GiB) and
  `Qwen4-35B-A3B-MTP.strata` (~0.35 GiB) (official history `:22–45`;
  `artifacts/checks/2026-12-09_qwen4-startup-offline-inventory.json:122–127`).
  Setup reported package-signature and per-file SHA checks, but no exact file
  digest was published (official history `:24–36`).

**Exact official pins: unknown.** The inventory
`artifacts/checks/2026-12-09_qwen4-startup-offline-inventory.json:117–134`
records ten official startup inputs with null SHA-256 and null exact byte
size: the generated BAT, bound config, Python image, serve entrypoint,
`strata.exe` dispatch, engine executable and the four model assets. The exact
absolute serve entrypoint is not transcribed in the supplied receipts, and no
tokenizer location is inferred. The exact resolved effective cwd - including any
`cd /d` target - and its ownership are also unresolved, as is their effect on
relative imports, DLL resolution and model-asset paths. The inventory's bounded
repository/artifact read found no repository mirror of these inputs, and the
installed host was not assessed (`:12`, `:129`;
`2026-12-09_qwen4-startup-offline-inventory.log:6`, `:12`). The authorized
read-only installed pass recorded below (2026-12-14) captured these pins; the
unknown status in this paragraph is the 2026-12-09 offline state.

**Separate non-executing installed verification (prepared offline; performed
2026-12-14 under owner authorization - see below).** If the owner separately
authorizes a read-only installed pass, it could establish:

- canonical paths for each officially pinned input, with ownership, containment
  and non-reparse ancestry;
- exact SHA-256 and byte size for each, against pins captured in that pass;
- the dependency graph: the serve import graph, native extension imports, the
  static DLL search mapping (an expected resolution order only, not proof of
  what is loaded), GPU device and driver metadata, the model and PLE assets, and
  the tokenizer - listed as an object to locate in that pass, never inferred
  here;
- the exact resolved effective cwd (including any `cd /d` target), its
  ownership, and the resulting resolution of relative imports, DLLs and model
  assets;
- only an allowlist of sanitized configuration fields (for example `exe`,
  `port`, `model_name`, `--max-ctx`, and the reviewed KV/MTP/effort/thinking/
  Loop/vision declarations), fixed before the pass; never free-form arguments,
  environment or credentials;
- privacy-safe log metadata only (path, size and timestamps), never request or
  log text.

That pass would prove presence, identity and static resolution expectations
only. A static DLL search mapping is expected order, not evidence of what is
loaded; which DLLs, model members and PLE data are actually loaded needs the
separately authorized live observation below.

**Authorized installed read-only inspection (2026-12-14).** The owner approved
a single read-only, non-executing installed pass, and it was executed with
`scripts/checks/inspect_official_startup.py` (tests
`scripts/checks/test_inspect_official_startup.py`). The tool takes an explicit
`--root` (and `--models-root` only when `--hash-models` is asked), requires a
plain absolute root with every ancestor checked, selects the same
lexicographically last `candidate-*\control\run-qwen4*.bat` the app selects,
applies the same launch grammar (`--engine strata`, port `8083`, absolute
`python.exe` and `serve\server.py` under the root, exactly one `--config`),
and reports exact SHA-256 and size for the launcher, bound configuration,
interpreter and serve entrypoint. It reports the initial and effective working
directory (including each `cd /d` target) and refuses every redirect that is
outside the plain owned root or not a plain directory, not merely the final
one. Configuration output is allow-listed to `model_name`, `max_ctx` and the
reviewed fields (`cwd`, `log`, `tokenizer`, `qwen4_mtp`, `qwen4_mtp_mode`,
`lib_dirs`, `drafting`, `effort`, `thinking`, `backend`, `arch`,
`open_browser`, `shape_title`, `state_epoch`); other keys report names only.
Free-form configuration values, environment and credentials are never printed,
and log text is never read. Model assets and tokenizer contents are hashed
only when `--hash-models` is passed with an absolute `--models-root`; a
tokenizer directory must be plain and contained in the owned or models root.
The optional `--component-root` pass hashes bounded plain top-level files and
`rocm\bin` DLLs and only counts other directories, refusing links or reparse
points; it makes no import, dependency-graph or loaded-set claim. The tool
performs no import, launch, install or network action.
Tests: 13 synthetic cases (plain fixture with exact hashes, opt-in model hash,
tokenizer directory hashing and containment refusal, component-root
fingerprint and missing-root refusal, strict integer `--max-ctx`, declared
`cwd` mismatch, wrong port, batch metacharacters, a final redirect outside the
root, an outside redirect followed by an inside one, the cross-candidate
interpreter shape with `candidate-0.1.52` Python and `candidate-0.1.75.2`
launcher/config, relative root, malformed configuration, missing interpreter)
- 13 passed, exit 0; the static repository check exited 0 with `failures: []`
(`artifacts/checks/2026-12-14_official-startup-inspector-unittest.log` and
`...-repository-check.log`). The final installed pass ran:

    python -B scripts/checks/inspect_official_startup.py --root D:\Codex\strata
        --models-root F:\Strata-data --hash-models
        --component-root %LOCALAPPDATA%\Strata\components\shapes\q4_lite\engine\0.1.75.1-windows-x86_64-hip-rdna3

and exited 0 (`inspected`). The ignored raw receipt is
`artifacts/checks/2026-12-14_official-startup-installed-inspection-final.log`;
the durable allow-listed pin record is
`docs/operations/2026-12-14-official-startup-installed-pins.json`.

Exact pins captured (SHA-256, bytes): launcher
`run-qwen4-35b-a3b-compact.bat` `dba187fe8febc1df3e055f9c295d9598a13b2ed1e177f061a0430067d0507575`
(371); bound config `strata-qwen4-35b-a3b-compact.json`
`fae3a8ef670b9173864cb6891e3f29c474da84e89d3c690bebb7b5b61e663d7b`
(1,387); interpreter `candidate-0.1.52\control\python\python.exe`
`5d4228a6447fbd60653132ca692fbcf1da95c8229b05ad50176f5046b2401e90`
(91,648); serve `candidate-0.1.75.2\control\serve\server.py`
`3559e37576da8673cf409883c93104aff7f7448d03d005bec919cb1482bc6474`
(683,865); model `Qwen4-35B-A3B-Compact.strata`
`57bd0ebba1813cbbc0677803fe63ea35a09bb6131273da765a8a2dde979a4829`
(11,489,329,152); PLE `Qwen4-35B-A3B-PLE-Q4.gguf`
`2d98fe1c307fa80497dfc5e10ac47afddee0154a210f420431fe51831cda2c60`
(11,520,226,288); vision `Qwen4-35B-A3B-Vision.strata`
`950cf1924f70cc7022d77a8608e2530441c877c4668095571392ded39f2005b0`
(893,190,144); MTP `Qwen4-35B-A3B-MTP.strata`
`a88c15d27b271bb379ff03755c49bea761d5c17ec55ddb0b3ef36e1a3eebcbc2`
(375,226,368); tokenizer directory
`D:\Codex\strata\strata-native\packs\qwen4-35b-a3b-compact\tokenizer`
(5 files, 10,088,624 bytes total, composite
`84afa2fa8932c18a065188e29d02d5b97cbf47118973477ae5560aa4fe4f9f53`);
installed engine component
`%LOCALAPPDATA%\Strata\components\shapes\q4_lite\engine\0.1.75.1-windows-x86_64-hip-rdna3`
(27 hashed files, composite
`99a0dd28a6508ff4dac019517151549bf4a2305655afda3323152cecc01d2e5c`),
including `strata.exe` `2a8be838f8e559769fea15337963f6cd1fbdb6ed126e4c57bbcce5d81e85352f`
(119,545,344), `strata-q4-lite.exe`
`f277b7f5b0ac2ccb3ad51ec9b97e2e5a753baffa31b2b1b970d8b0a31cc263fd`
(54,568,960), `engine-component.json`
`6e9bf49c3f90f23b93c9516a161f6f835e103d9784a6dee812e925ed425652d0`
(250,419) and `BUILD.json`
`c26b49529eeb4505bbb2fab0476ae7bd2271e94846b6d700e9885b4ccee5ae9d`
(1,936); other component directories are counted only (`licenses` 6/52,676;
`tuning` 2/2,056; `rocm` 1,035 files, 347,560,703 bytes overall, with its
`rocm\bin` DLLs included among the 27 hashed files). The two composite digests
are curator-computed as the SHA-256 of the sorted LF-terminated
`name sha256 size` rows (or `path sha256 size` for the component) from the
final log; the tool itself does not emit them. Initial and
effective working directory both resolve to the plain owned
`D:\Codex\strata\candidate-0.1.75.2\control`; the BAT has one `cd /d` to that
same directory, and the config `cwd` matches it. Allow-listed config fields:
`model_name` `qwen4-35b-a3b-compact`, `max_ctx` 131072, `arch`
`qwen4exp_q4_lite`, `backend` `hip`, `drafting` `off`, `effort` `high`,
`thinking` `on`, `qwen4_mtp_mode` `auto`, `open_browser` false, `state_epoch`
1, `lib_dirs` empty, plus the paths above; other keys present are only
`args_written` and `ui_thinking_written` (names only). Log metadata: path
`D:\Codex\strata\candidate-0.1.75.2\control\strata-qwen4-35b-a3b-compact.log`,
exists true, 18,712 bytes, `content_read` false.

This pass establishes presence, identity and static path expectations only.
Nothing was spawned or imported; loaded DLLs, model/PLE members, listener
ownership and the actual 8083 state are not observed. Independent review
returned a scoped ACCEPT (Muse Ember 1.1 Free) with non-blocking suggestions
only; it covers this read-only tool and pin record, not live, cleanup or
rollback acceptance. The live trial remains NON-RUNNABLE and needs its own
distinct authorization.

**Dynamic proof needs a distinct authorization.** Actual loaded members, the
fate of the owning process and its children, the exact 8083 listener owner,
rollback of any written path, and an owned idle boundary cannot be established
by the non-executing pass. They need a separate, separately authorized live
phase with an owned idle boundary, a captured write set and an owner-scoped
stop. None is authorized, demonstrated or claimed here; the prospective trial
above remains NON-RUNNABLE.

**Offline write-set tool and cleanup proposal (2026-12-14, not live).** The
selective capture/restore helper `scripts/runtime/official_trial_writeset.py`
with synthetic tests `scripts/checks/test_official_trial_writeset.py` now exists
offline: 11 tests passed, exit 0, and the documented repository check exited 0
with `failures: []`
(`artifacts/checks/2026-12-14_official-trial-writeset-{unittest,repository-check}.log`).
It refuses links/reparse points, outside-root and duplicate targets,
directories, credential-looking names and an existing receipt; logs are
metadata-only and never rewritten; restore preflights every target and backup
hash before mutating anything. It captured nothing and performs no process or
memory action. A proposed managed owner-scoped cleanup route (detached
per-engine broker owning a Windows Job Object with kill-on-job-close, verified
Stop through its own job handle only, no name/port stop or unpinned fallback) is
recorded in
`docs/operations/2026-12-14-official-trial-writeset-and-owner-cleanup.md`; it is
proposal only, not implemented. Owner decision on that design and scope, an
authorized write-set capture, and a separate live authorization remain unmet.
The stopped-to-loaded trial stays NON-RUNNABLE.

**Owner-pipe fixture boundary.**
`scripts/checks/test_official_owner_pipe_contract.py` pins the Windows handle
contract used when a host passes the official server's `--owner-fd 0`:
descriptor 0 of a child started with `stdin=PIPE` is a FIFO, a read reaches EOF
when the last write handle closes, `close_fds=True` does not inherit an unrelated
handle, and a detached broker can hold the only writer so a restarted app can
ask it to close (`:1–26`, `:243–283`, `:329–411`). Its children are synthetic runs
of the same file, started hidden and ended only through their exact `Popen`
objects (`:22–23`, `:198–214`). That contract models the installed Strata
runtime host's `strata_control/runtime.py` launch with `--owner-fd 0`, not this
app's official start: `start_plan` gives `cmd.exe` stdin null
(`official.rs:794–803`), the exact BAT arguments remain unknown, and no owner
pipe is supplied by the app. The fixture proves no cleanup for an app-launched
official engine, and it is not a recommendation to execute either the fixture
or the engine.

**Scope.** This subsection concerns only the official Qwen4 path. It says
nothing about the generic controller launchers, the uncensored trial or the old
llama.cpp route.

### Official launcher working directory - checked ancestry and permitted cwd targets (2026-12-09, GPT-6 Sol scoped ACCEPT)

Offline working-source correction to the dependency trace above, for
`scripts/runtime/interfence-engine/src/official.rs`. No other file was edited
(ancestry log lines 169-170), and nothing was installed, launched, rebuilt or
promoted. Model: SubQ Savant 1.4 Free
(`opencode-go/subq-savant-1.4-free`; ancestry log line 5).

- Corrected working source: `official.rs` SHA-256
  `F2D4C61851FF41712BB8CCC37932B0DDB929AAA6B8218BBD2873F3626529D5A0`
  (67,350 bytes, 1,538 lines; ancestry log line 155). This is a working-source
  identity, not a package, EXE or installed identity.
- Evidence: `artifacts/checks/2026-12-09_official-launcher-owned-cwd-ancestry.log`
  lines 50–110. The earlier first-round cwd receipt,
  `artifacts/checks/2026-12-09_official-launcher-owned-cwd.log`, is preserved
  unchanged; its own receipt records
  `A80345DDD5C5B6514CEB4B1A2C3BB70C3ECFC66FE2C91CAB6819740D050D4412`
  (60,087 bytes, 1,369 lines; lines 131–133).
- The walk is now anchored at the volume/share root: every prefix from `C:\`
  (drive) or `\\server\share\` (UNC) down to the target must be observed as a
  plain directory before `contained` canonicalizes anything, and the root is a
  checked prefix rather than a trust anchor. Drive-relative, rooted, relative,
  `..`, device and mixed verbatim spellings are refused (lines 33–48,
  123–125).
- Every permitted cwd target is checked before the 8083 probe/spawn: the
  launcher's initial working directory independently in `verify_plan_with`,
  and each accepted `cd /d` target - a second `cd /d` outside the root is
  refused, while a benign owned pair stays accepted because every redirect is
  validated (lines 45–48, 119–135). `start_plan` itself was not called,
  because it probes port 8083 and would spawn; its pre-spawn checks were
  called directly (lines 14–17).
- Red proof before the anchored walk: exit 101 - 12 passed, 1 failed
  (`an_ancestor_of_the_root_that_redirects_is_refused`) (lines 50–76).
- Green after the walk: the official module ran 14 focused tests, all passed,
  exit 0 (lines 78–88); the whole release test binary ran 150 tests, all
  passed, exit 0, with exactly one real-loopback test filtered (lines 90–98);
  the documented repository check exited 0 with `failures: []` (lines
  100–110).
- Reparse refusal is exercised through the injected directory observation,
  not a real junction: creating one would be a shell or privileged operation
  outside the boundary, and none was attempted (lines 112–118, 137–148).
- Limits: point-in-time only. An ancestor can be renamed or re-pointed between
  validation and spawn, `cmd.exe` resolves `cd /d` itself when the BAT later
  runs, and there is no post-spawn working-directory or process-identity check
  (lines 137–150). Nothing here proves an installed runtime, the official
  engine or a live launch.
- Independent GPT-6 Sol review: ACCEPT, scoped to this working-source
  correction only. It is not a package, deployment, install, activation or
  card acceptance.
- No check was rerun for this record; every count, exit status and hash above
  is exact readback from the two receipts. The retained package and its EXE
  pin are unchanged.

### Official Qwen4 startup offline app package - cwd-guarded recovery, re-reviewed (2026-12-09)

Follow-up to the retained app package note ("Official Qwen4 startup offline app
package - 2026-12-09 follow-up") and the cwd ancestry ACCEPT above. Offline
exact-build and package record only: this is not an installed, live or
official-startup approval. No source or binary was edited, nothing was rerun,
no process was interacted with and no installed path was read. Model recorded
in the log header: SubQ Savant 1.4 Free
(`opencode-go/subq-savant-1.4-free`; log line 5).

- Evidence: `artifacts/checks/2026-12-09_qwen4-startup-offline-app-cwd.log`
  (552 lines): recovery status 11-26, build command and stdout 128-140,
  package verification 428-469, source tie 475-502, exit ledger 507-515,
  limits 524-539 and scratch cleanup 542-550.
- Current reviewer status: **ACCEPT** - independent GPT-6 Sol re-review,
  scoped to the offline exact build and package only. No rerun was authorized
  or performed, and there is no installed, live or official-startup approval.
- Historical, retained: an earlier review returned **CHANGES REQUESTED with
  approval withheld** because the original child and wrapper exits were
  `NOT_PERSISTED`, the wrapper was last observed alive, and the artifact
  verification and Cargo finish line were not exit receipts. The new evidence
  supersedes that verdict as current status; the earlier verdict stays
  historical and is not deleted.
- Final recovered exits (lines 13-25, 507-515): `CHILD_EXIT_STATUS=0` and
  `WRAPPER_EXIT=0`, recovered verbatim from the bounded job result after the
  job completed; the exit ledger now records original build child 0 and
  original build wrapper 0. The compiler finish line is still not a child or
  wrapper exit, and no exit is inferred from it (line 26). Wrapper PID 31308 is
  gone, and the scratch was removed only after the original job completed
  (line 550).
- Exact package (lines 428-469): seven members `[assets/logo.svg,
  control/backend_updates.py, control/start_runtime.py,
  control/strata-latest.ps1, interfence-engine.exe, interfence-engine.ico,
  README.md]` plus `SHA256SUMS`
  `8C4C5667FAAC990B8F608E47D2B37B5AC9D4B365D3552219153D6F67946745E4`
  (610 bytes); package fingerprint
  `06039198d71ad303a09d40741d96f0b28e8e321df76dade0f0227c9cada9c186`;
  `READBACK_OK=True`; `RETENTION_FILES=8 DECLARED=7 MISMATCH=[]
  MANIFEST_MISMATCH=[] RETENTION_OK=True`; `RETENTION_EXIT=0`,
  `PACKAGE_VERIFY_EXIT=0`, `FAILURES=[]`. The seven members are verified and
  retained with their manifest.
- EXE (lines 139-140, 443, 463, 487):
  `83DE1370AB6F360B0929288B612BA19767306EC4B51DF6C3D8285FCE929CF9C0`,
  8,142,848 bytes. It differs from the earlier retained EXE `E2E84EF7…9F9E`
  (8,139,264 bytes) while six of the seven prior receipt members are
  byte-identical (`OLD_RECEIPT_MEMBERS=7 IDENTICAL=6
  DIFFERING=[interfence-engine.exe]`, line 453). Byte reproducibility is not
  claimed, and the new EXE identity still needs its own independent review
  (lines 529-533). PE readback: `PE_MZ=True PE_SIGNATURE=True
  PE_MACHINE=0x8664 PE_SUBSYSTEM=2` (line 455); helper
  `8AE8D39C6D2250AEFC24794932DF3A2E6054A7BB00CF7E3EEECF40B6E5B733F7`
  matched source, copy and embedded bytes at offset `0x42C216` (38,392 bytes,
  one occurrence); icon `1013434015A71BB5EBE070FBC545E5087FA500D15F2EFEC44F8BDCBB7C0080B1`
  has 7 images (lines 456-457).
- Input pins (lines 424-426): all 25 reviewed inputs matched their pins before
  and after - 24 inventory pins plus the accepted `official.rs` cwd-fix
  revision
  `F2D4C61851FF41712BB8CCC37932B0DDB929AAA6B8218BBD2873F3626529D5A0` - and
  all 8 local checkout app files and all 8 previously retained package files
  were byte-identical to their pre-build snapshot (43 records); `app/` was not
  replaced.
- Non-executing source-to-EXE tie only (lines 475-505): two cwd-guard literals
  each found exactly once in an isolated marker binary and in the app EXE;
  `TIE_EXIT=0`, `FAILURES=[]`. The isolated binary is not byte-reproducible,
  so only literal presence and offsets are claimed. It ties the exact input
  and a compiler receipt to EXE bytes and does not prove runtime behavior.
  The first tie attempt exited 1 with `DEPINFO_MISSING` only; the dep-info
  lookup was corrected and the tie rerun at 0, with no build output changed.
- Reused receipt (lines 517-522): the `official.rs` cwd ancestry receipt (14
  focused tests, 150 release tests with one real-loopback test excluded,
  static repository check 0) was read, not rerun; `official.rs` is unchanged
  from that accepted revision.
- Cleanup (lines 542-550): `CLEANUP_REMOVED_FILES=1342
  logical_bytes=452837688`; `CLEANUP_TARGET_ABSENT=True CLEANUP_EXIT=0`. The
  retained package and this log are outside the cleanup scope.
- Limits (lines 524-539): offline compile, packaging and byte checks only; no
  live app, UI, model load, controller or service observation. No network
  access (`CARGO_NET_OFFLINE=true`, locked cache). The free-space increase is
  observed concurrent machine activity, not attributed to this build.

## Candidate inputs for review (not approved, no live claim)

Read-only record from two offline receipts. Nothing here is approved,
deployable or live-verified.

- `artifacts/checks/2026-12-08_candidate-package-gap.log` (96 lines; "gap").
- `artifacts/checks/2026-12-08_candidate-import-closure.log` (241 lines;
  "closure", especially lines 150-235).

No installed path was read and no service, API, network or Git mutation was
made (gap lines 2, 95; closure lines 2-6). These receipts contain no
credentials and no install commands.

### Snapshot inventory and Git state

- 89 working-tree manifest entries verified: `MANIFEST_ENTRIES=89
  MISSING_ON_DISK=[] HASH_MISMATCH=[]` (gap line 9). This is a working-tree
  match, not live equality.
- 27 descriptor modules: `RUNTIME_PINS=27 DESC_COUNT=27
  DESC_MATCHES_MANIFEST=True` (gap line 10).
- 26 of the 27 controller modules are omitted by the seven-file app package;
  only `backend_updates.py`
  (`087016871818327C973BE2ED47D4B056F1AD0A54851EBBD469B0867D675590E7`) is
  included. `start_runtime.py` and `strata-latest.ps1` are launchers, not
  controller modules (gap lines 38-40, 85).
- No live equality: the deploy bytes are uncommitted working-tree data, and
  `qwen4_runtime.py` is untracked - pinned by the working-tree manifest and
  descriptor but absent from the Git index (gap lines 63-67, 93). The pins are
  therefore not a clean Git baseline. `qwen4_runtime.py` is unchanged against
  `26dc45b3761309b94ef9a4b04ba62cbb23dab225c937ab29dd5eb7ef41b09df6`
  (closure line 192) yet still untracked.

### Source -> snapshot -> install mapping

`scripts/runtime/<file>.py` ->
`deploy/runtime/cybertiel-native-allocation-d-2026-12-05/<file>.py` ->
`D:\Codex\strata\runtime\cybertiel-native-allocation-d-2026-12-05\<file>.py`
(closure lines 153-164). These are path mappings, not staging instructions or
an approved candidate list. `snapshot_deployment.py` copies live runtime bytes
into the snapshot and re-pins; `restore_strata.py` puts verified pinned bytes
under the target tag. Neither was run (closure lines 160-164).

### Eight files with no snapshot pin

Neither a pin nor a file exists at the exact snapshot path (closure lines
166-176); current source SHA-256:

| File | Source SHA-256 | Reach |
| --- | --- | --- |
| `editable_model_profiles.py` | `f45d506379c8acb30b660b0f95dee8f7fc02bde4d7507da88d4307e13f6b1a8c` | startup |
| `model_profile_versions.py` | `5c240e96d15fd8050a82a82cdeec6f36e5255acd9f8de205887de5328b1ef4f2` | startup |
| `windows_memory_census.py` | `fccb6db14384db8bcf10b6188c843f01d828cf00ee9f1725067348d1fee35dae` | guard direct |
| `interactive_load_fallback.py` | `d240e5196cf84cb5d63defef89e7c024f8ba10f49c303d18e1dde474eedf17b2` | conditional |
| `host_ram_comparison_policy.py` | `2283c5a0b144a7aa08135d24816b333ea54cedbb4c71374e9b7f662565593a7a` | conditional |
| `host_ram_generation.py` | `4ef43edcd1597f298934c10807c3a795e0e6d26565a7fe053ae5b0d40508f701` | conditional |
| `expert_placement.py` | `2ccde37e650427d96d8670b5d7b47bb3d110f12ff2bf286cec2421eee41bab87` | conditional |
| `native_workspace_runtime.py` | `899aacb130d5e284690871a5a9e77027f65571928dc781644c5f2a06e2c84349` | conditional |

- Startup: `model_controller.py:1523-1562` imports `ProfileEditor`, and
  `editable_model_profiles.py:54` imports `model_profile_versions` at module
  level; both are required at startup even with no sampler declaration
  (closure lines 53-68).
- Guard direct: `guarded_qwen_backend.py:18` imports `qwen36_allocation_guard`,
  whose module-level import of `host_memory_sample` from
  `windows_memory_census.py` (`:25`) always executes; the census call at
  `:1291` being conditional does not make the import conditional (closure
  lines 80-85).
- Conditional, not authority to run: `interactive_load_fallback.py`
  (`routing_backend.py:182-186,363-380`), `host_ram_comparison_policy.py` and
  `host_ram_generation.py` (comparison only), `expert_placement.py` (declared
  or derived placement), `native_workspace_runtime.py` (native-workspace
  declaration or derived adapter) (closure lines 93-111).

### Existing-pin differences

Eleven controller modules differ between source and snapshot:
`agentic9b_models.py`, `agentic9b_runtime.py`, `allocation_adapters.py`,
`benchmark_service.py`, `cybertiel_model.py`, `guarded_qwen_backend.py`,
`model_controller.py`, `native_allocation_runtime.py`, `physical_residency.py`,
`qwen36_allocation_guard.py`, `routing_backend.py` (gap lines 23-34). The full
source/pin SHA table is closure lines 178-190 (pin -> source at gap lines
23-34); it is cited, not approved. Unchanged pins checked include
`native_backend.py`
`5eb891d70445aadfbefc3651086271b69b2ea5295c15d8adc95ea4cd1c94db61`
(closure line 191) and `qwen4_runtime.py`
`26dc45b3761309b94ef9a4b04ba62cbb23dab225c937ab29dd5eb7ef41b09df6`
(closure line 192). The pinned `benchmark_service.py` bytes were checked
directly:
`1b1978d38c437ffb8aadd7b21727bab27b3adbca5a27ef2003b2b409bb7d296e`
(closure lines 193-195).

Import closure is a static upper bound, not a startup or deployment list:
`FULL_LOCAL_CLOSURE (34)` includes the entrypoint and every locally named AST
import, including imports inside functions (closure lines 16-23).

### Descriptor, catalog and pinned default profile

- Controller launch descriptor `deploy/runtime/controller-source.json`:
  complete 27-module digest list at `:4-32`, aggregate
  `DESCRIPTOR_SHA256
  b67439d3286da1448068231e00964cc84be1fc168870defcb759402fbda9f4c2`,
  `pin_matches True`, directory
  `D:\Codex\strata\runtime\cybertiel-native-allocation-d-2026-12-05`, files 27
  (closure lines 197-208, 231; gap line 10). Its digest list must bind the
  exact reviewed flat Python set, and the manifest separately pins the
  descriptor and module bytes. The controller helper's backend root
  configuration `strata-coder-uncensored-latest.json` maps to
  `deploy/launch/strata-coder-uncensored-latest.json` (closure lines 227-228).
- Catalog raw bytes: `CATALOG_SHA256
  380f89ac5f8798bf418534c4adcd0efb055e433201f20ee07effb8cdd28d6dcd`,
  `pin_matches True` (closure line 232).
- CyberTiel baseline default profile - baseline only, pinned and ineligible for
  edit: `profiles/cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-v1.json`,
  `sha256=cf01631f246b036192bc5be6af8817685d9ed783d40da3cbb5253c3f95b21ad3`,
  `qwen_guard=cybertiel-conservative-v1`, `profile_pin_matches=True` (closure
  lines 234-235). Line 234 pins the baseline default; line 235 shows no public
  mirrored profile opts into sampler edits (0 sampling_edit). This profile is
  not a sampler opt-in. A separate eligible conservative test profile remains
  unprepared: it needs a future explicit declaration and new pins.
- Backend config snapshot pin
  `fc6e84e8e6f8ac335a669d0ed88df61a202b3725a8f86564e4f79ca1e7206c24`
  (closure line 233); manifest
  `f148739b58a51ba53603313fff69b1931d4498d996719632cfa6a64090c3abf5`
  (closure line 230).
- No catalog entry in either section declares `interactive_load_fallback` or
  `host_ram_comparison`. No mirrored profile declares sampler edits, fitted
  placement or native workspace; 21 benchmark profiles declare native
  allocation (closure lines 235-236, 237-241).

### App package and helper

- Accepted seven-file package: `PACKAGE_FILES=7 PACKAGE_BYTES=8582410`
  (gap line 37).
- Package EXE
  `92222C2E8D024057C65B96A9144997481D01A851D35DF4F88308575D03079AA0`
  (8,139,264 bytes) differs from the repository `app/interfence-engine.exe`
  `52C929E22BFBEBDB42B3A706C6BEA6787A7ABA6C9352A5276B74B169B46342F8`
  (7,658,496 bytes) (gap lines 44-45).
- The accepted EXE lived in the deleted temp target: `install_absent=True
  target_absent=True`, 1,325 files and 451,134,706 logical bytes removed
  (gap lines 49, 91). It cannot be re-verified; the repository EXE is older.
- Byte-matched helper:
  `HELPER_SHA256
  8AE8D39C6D2250AEFC24794932DF3A2E6054A7BB00CF7E3EEECF40B6E5B733F7`;
  source, copy and embedded binary bytes match at offset `0x42A0DE` (gap
  lines 38, 47).
- Six of seven package inputs are byte-identical now and pinnable; the EXE is
  the absent seventh. A freshly built and pinned app is required for any later
  live step; no rebuild was done (gap lines 44-49, 91).

### Official engine and tools (outside the controller path)

- The official app row uses `scripts/runtime/interfence-engine/src/official.rs`
  and its separately verified generated launcher/config; it does not use
  `qwen4_runtime.py`, the pinned controller llama.cpp adapter (closure lines
  126-132; `docs/operations/2026-12-08-qwen4-stopped-inventory.md`).
- `official_owner_control.py` and `official_profile_revisions.py` have no
  matching literal name in the scanned runtime or named Rust/PowerShell launch
  sources; `verify_host_ram_candidate.py` is an offline driver (closure lines
  46-48, 126-132). Snapshot/restore/build scripts and offline benchmark runners
  are tools, not the lazy benchmark service used by Stop (closure lines
  131-132).

### Benchmark service incompatibility

Prior audit (2026-12-08, retained):

- The current `benchmark_service.py` is a 747-added-line foreign rewrite,
  unapproved (gap line 88). Source
  `fe3973c2dcacfd1710fbf35b662af2f8505a3efcfd5dd04f746b3c4175cf5820` vs pin
  `1b1978d38c437ffb8aadd7b21727bab27b3adbca5a27ef2003b2b409bb7d296e`
  (closure line 183).
- The pinned `prepare()` has no retirement check: its lock at pinned line 206
  only tests worker liveness (closure lines 40-42, 141-143). The pinned
  `start()` retiring check at line 242 does not protect `prepare()` (closure
  lines 41, 141-143).
- Strict Stop resolves `BenchmarkManager` even with no benchmark request
  (`model_controller.py:697`); manager construction uses the pinned benchmark
  datasets/registry/history imports and starts no job (closure lines 69-73).
- The current dirty file's `prepare()` guard at lines 378-380 is mixed into the
  unapproved rewrite (closure lines 43-45, 136-145). Do not copy the whole
  dirty set or repin the live install: the working-tree manifest pins live
  bytes at `D:\Codex\strata`, and pinning the whole set would also pin the
  unapproved rewrite (gap lines 88-93; closure lines 149-151).
- No deployable candidate is promised or approved (gap line 92; closure line
  151).

Independently ACCEPTED per-file candidate (2026-12-08):

- `artifacts/checks/2026-12-08-strict-stop-benchmark-candidate/benchmark_service.py`,
  SHA256
  `e574122c7daa2cb0dfecd9ef4317f9eab2a217b96a00171e7fa979d852b50433`,
  27027 bytes: the pinned baseline plus one two-line lock guard (+129 bytes)
  and nothing else.
- The baseline pin is the exact inverse: `inverted_sha256
  1b1978d38c437ffb8aadd7b21727bab27b3adbca5a27ef2003b2b409bb7d296e`,
  `inverted_bytes=26898`, `inverted_matches_pin=True` (log lines 50-57).
- Evidence: `artifacts/checks/2026-12-08_strict-stop-benchmark-candidate.log`
  lines 19-57 (pin, build, complete diff, inversion) and 59-121 (runs and
  result).
- Focused `StrictRetirementTests`: 9 passed, exit 0, with the exact candidate
  loaded against the current controller and a synthetic ephemeral loopback;
  the driver verified the candidate SHA, module file, `prepare()` code
  filename and one guard occurrence (log lines 59-87).
- Original regression on the unmodified pinned baseline: exit 1, `200 != 503`
  (the interlock test expected 503) (log lines 88-115).
- The wrapper's trailing `ABORT: SystemExit: 0` is misleading; it follows
  `status=COMPLETE` and is a zero exit (log lines 116-124).
- Offline `delivery_check` on the candidate and receipt: ok (not rerun for
  this record).

The broad rewrite remains outside this candidate's scope. This per-file result
is not a full bundle, deployment, installed or live proof, and the package and
sampler requirements above still apply.

### Isolated 34-member controller bundle (offline review object)

Accepted isolated bundle record. Scope is an offline review object only: it has
no launch descriptor, catalog opt-in, app, deployment, live or card acceptance.

- Manifest: `artifacts/checks/2026-12-08-controller-bundle-offline/MANIFEST.json`,
  full manifest SHA-256
  `f370fe47d6511f2cb26304d6dfba2fae72b2c8470d5315741db138133c63971e`
  (canonical JSON with the manifest field omitted; `REVIEW.md` lines 8-10).
  This is a review fingerprint, not a deployment manifest (`MANIFEST.json`
  status; `REVIEW.md` lines 6-10).
- Members: 34 modules. 15 are baseline files inherited from the deploy pin;
  `benchmark_service.py` is the exact separate accepted candidate
  `e574122c7daa2cb0dfecd9ef4317f9eab2a217b96a00171e7fa979d852b50433`
  (27027 bytes); the other 18 are observed current-source modules and are not
  individually approved for deployment (`REVIEW.md` lines 49-87;
  `MANIFEST.json` payload).
- Static closure is 78 local edges, but only 7 modules were actually imported
  in the 9 passing strict-retirement tests. The optional model-load fallback
  feature was not exercised (`interactive_load_fallback` was among the 27
  modules not imported by this test). Separately, the origin checks showed no
  checkout or installed module fallback in the actual tested run
  (`artifacts/checks/2026-12-08_controller-bundle-offline.log` lines 51-104,
  107-165).
- Suite result is OK (`TEST_STATUS: testsRun=9 failures=0 errors=0 skipped=0
  successful=True`, log lines 72-88, 164). A direct `delivery_check` observed
  status 0, but the logfile carries no separate external exit marker
  (log lines 164-165).
- Reviewer caution, recorded but not acted on: one assertion is documentary
  only, not independent main-execution evidence. Do not change the accepted
  artifact or repeat the tests for this suggestion.

#### 18 observed-current-source module dispositions (2026-12-08)

Independent GPT-6 Sol review groups recorded ACCEPT (scoped) for 11 modules and
WITHHOLD for 7 modules in the requested trial scope. The table is keyed to
`MANIFEST.json` fingerprint
`f370fe47d6511f2cb26304d6dfba2fae72b2c8470d5315741db138133c63971e`; each
SHA-256 is the exact full entry from that manifest. The rehash receipt
`artifacts/checks/2026-12-08_controller-module-review-pins.log` lines 107-110
read `PIN_FAILURES []`, `RESULT PASS`, `EXIT CODE: 0`: all 18 matched their pin
and the current source at observation time (`unchanged_from_manifest=True`).
Subsequent fixes are separate and do not alter these pins or dispositions. The
audit approved only the scope indicated per row - this is not "11 approved to
deploy". No installed change was made; the bundle remains an offline review
object.

| Module | Manifest SHA-256 | Disposition | Approved scope or reason |
| --- | --- | --- | --- |
| `agentic9b_models.py` | `a2d0b67dae751c2078cbdb5fcdc5ef5fd2a698edd60dee75c65d3351f3532d04` | ACCEPT - scoped | Offline inclusion only. |
| `agentic9b_runtime.py` | `822de40e661c2b7734e3538495c2c56ac15afa094a6d8472d2f11c0f354c21f4` | ACCEPT - scoped | Offline inclusion only. |
| `allocation_adapters.py` | `1097c2a1ee425b699d668b109359de063b4b4b5826f871f61f14d88258c37f6b` | ACCEPT - scoped | Source-only copied-weight opt-in shape. |
| `cybertiel_model.py` | `3638c0188eaff8c8f63aa3470168edf64dfceb057ccbd41f0c1ec76719664fa1` | ACCEPT - scoped | Source-only exact copied CyberTiel recipe shape. |
| `editable_model_profiles.py` | `f45d506379c8acb30b660b0f95dee8f7fc02bde4d7507da88d4307e13f6b1a8c` | WITHHOLD | Corrupt older history not checked when the current profile is valid; the integrated next load is not proven. |
| `expert_placement.py` | `2ccde37e650427d96d8670b5d7b47bb3d110f12ff2bf286cec2421eee41bab87` | WITHHOLD | An unmet reserve returns a plan; calibration and completeness are not verified. |
| `guarded_qwen_backend.py` | `d9ee8a6b8d0e869005c07ab12800a39c9a8c004e24d6d22282350baf7e0915d9` | ACCEPT - scoped | Unloaded dependency only. |
| `host_ram_comparison_policy.py` | `2283c5a0b144a7aa08135d24816b333ea54cedbb4c71374e9b7f662565593a7a` | ACCEPT - scoped | Dormant only; no comparison activation. |
| `host_ram_generation.py` | `4ef43edcd1597f298934c10807c3a795e0e6d26565a7fe053ae5b0d40508f701` | ACCEPT - scoped | Dormant only; no comparison activation. |
| `interactive_load_fallback.py` | `d240e5196cf84cb5d63defef89e7c024f8ba10f49c303d18e1dde474eedf17b2` | ACCEPT - scoped | Dormant only; no measured cutoffs. |
| `model_controller.py` | `381ba7ab79c36c3e3bf88c32266de5cde6700854e51c015f9a919fc1e328c235` | WITHHOLD | Unloaded Idle sentinel misclassified; stale next same-model load. |
| `model_profile_versions.py` | `5c240e96d15fd8050a82a82cdeec6f36e5255acd9f8de205887de5328b1ef4f2` | ACCEPT - scoped | Offline storage only. |
| `native_allocation_runtime.py` | `eee9895765f1c49dd5dab3fdb4a521283cdad3ed0ce5c9d7ef3b75a76a9ba875` | WITHHOLD | Commit-only native evidence is insufficient for the RAM gate. |
| `native_workspace_runtime.py` | `899aacb130d5e284690871a5a9e77027f65571928dc781644c5f2a06e2c84349` | WITHHOLD | Manifest/member containment. |
| `physical_residency.py` | `134f853b28575535c4e49abdb02ced964dcefb8842bd32918e7a0e88c1bec9a3` | ACCEPT - scoped | Unloaded/synthetic owned-process only. |
| `qwen36_allocation_guard.py` | `1f2099bffea329a0f1291d3246d25d7bf26910a8abaa05df0850aaeb09637e6f` | WITHHOLD | Copied-model trial: the paired pinned `native_log_observer.py` can attach copied control despite contradictory load-mode records. The reviewer retracted the empty-poll loss finding; the baseline passes that case. |
| `routing_backend.py` | `6ea0c56660f2e0c69073b36af44d135a57f8894caec9f821237e401f62713121` | ACCEPT - scoped | Future, separately authorized unloaded Serve -> strict Stop/Restart only. |
| `windows_memory_census.py` | `fccb6db14384db8bcf10b6188c843f01d828cf00ee9f1725067348d1fee35dae` | WITHHOLD | PowerShell window flags; no timestamp or freshness for GPU gauges. |

Retirement routes are unchanged. The exact strict route is `/v1/retire` with
exactly `strict: true` and an `owner` receipt, served by `retire_strict` under
one immediate maintenance lease: it never queues and refuses on any running or
queued request, a benchmark or dataset worker, a transition or retirement in
progress, or an inexact receipt. The legacy `/v1/retire` without `strict` stays
intentionally supported and queues on the request gate. Corrections dispatched
separately for the controller/profile pair (`model_controller.py`,
`editable_model_profiles.py`) and the copied-loader observer
(`scripts/runtime/native_log_observer.py`) do not alter the audited pins or
their dispositions. The observer correction was independently ACCEPTED in
working source only, at SHA-256
`4600c8f52b69bcdcb75a15a891026cb05d5a0587eb636393b0733db0660d8c09`.
Receipt: `artifacts/checks/2026-12-08_copied-loader-observer.log` (lines
8–13, 49–88 and 102). The baseline ran 2 tests with 3 failing subcases
(exit 1); the corrected observer passed those 2 tests and 3 adjacent tests
(exit 0). The static check reported no failures (exit 0). The old bundle and
pins were not edited, and no copied-model trial was proven.

#### windows_memory_census working-source correction (2026-12-08)

The old pin row above is retained: `windows_memory_census.py` remains WITHHOLD
under manifest SHA-256
`fccb6db14384db8bcf10b6188c843f01d828cf00ee9f1725067348d1fee35dae`. A separate
working-source correction was reviewed and accepted for offline behavior only,
at SHA-256
`0286be5d2f1a9bbe9a9911de49a71a429b202517ee1a0d915a86625bf665eba8`.

- The Windows subprocess is started hidden.
- Optional failures are reported as unavailable, sanitized.
- The GPU diagnostic records exact before/after identity and timing, not
  freshness.
- 16 mocked tests passed and the static check exited 0. Evidence:
  `artifacts/checks/2026-12-08_windows-memory-census-gpu-diagnostic-r2.log` and
  `artifacts/checks/2026-12-08_windows-memory-census-repository-check-r2.log`.
- Unresolved: the broad formatter diff and the pre-edit provenance.
- No deployment, repin, real-GPU result or guard proof is claimed.

#### windows_memory_census GPU-diagnostic reconstruction - separately scoped reviewer ACCEPT (2026-12-08)

The old pin row above is retained: `windows_memory_census.py` remains WITHHOLD under
manifest SHA-256 `fccb6db14384db8bcf10b6188c843f01d828cf00ee9f1725067348d1fee35dae`.
A separate, separately scoped Reviewer ACCEPT (GPT-6 Sol) covers only this isolated
offline provenance reconstruction; it lifts no prior withheld trial and approves no
deployment.

- Receipt: `artifacts/checks/2026-12-08_gpu-diagnostic-reconstruction.log`
  (lines 22-106 and 133-140). The receipt itself ends `STOPPED FOR RE-REVIEW`
  (line 142); the ACCEPT is the separate re-review verdict.
- Baseline is the r3 bundle's retained census bytes,
  `fccb6db14384db8bcf10b6188c843f01d828cf00ee9f1725067348d1fee35dae` (13,713 bytes),
  not the full current working file; only the reviewed `gpu_process_memory` logic is
  reconstructed into it (lines 54-55, 133-135).
- Candidate:
  `artifacts/checks/2026-12-08_gpu-diagnostic-reconstruction/windows_memory_census.py`,
  SHA-256 `0b9a3c494fd6d4d6f76262f693181b5045d9ac11574d760fb945b8ab3f4cb4b1`
  (15,284 bytes) (lines 60-61, 119-120).
- Exact byte relation, exit 0: prefix equal with exactly 11,915 bytes on both sides,
  suffix equal with 0 bytes on both sides (lines 25-27). The candidate
  `gpu_process_memory` AST equals the reviewed working function (line 68).
- The stored 4,349-byte unified diff
  (`1b67024a0e3ff130c3e7880fcaf5918df9c3ea466e0b68c358e899334e05ff32`) is exactly the
  byte-level baseline -> candidate diff (lines 62-63, 67).
- 16 mocked `CensusContractTests` passed with the candidate imported from the isolated
  path (`0b9a3c49...`) and exit 0; `RESULT PASS checks=ok tests=passed` (lines 68-92,
  106).
- The offline `delivery_check` returned ok; neither the tests nor that check were
  rerun for this record.
- Working-tree helper imports and historical formatter changes remain outside this
  proof (lines 136-137, 140). No real process enumeration, PowerShell, GPU, runtime,
  service, network, app, model or install was touched; all process launch and counters
  were mocked (lines 138-139).
- r3 and its manifest pins are unchanged (lines 109-114), and the installed runtime was
  not touched (lines 138-139). Nothing was repinned or promoted: the old pin stays
  withheld, and there is no bundle promotion, deployment or live test (lines 109-124,
  130-131).

#### native_workspace_runtime working-source follow-up (2026-12-08)

The old pin row above is retained: `native_workspace_runtime.py` remains
WITHHOLD under manifest SHA-256
`899aacb130d5e284690871a5a9e77027f65571928dc781644c5f2a06e2c84349`. A
separate offline workspace-containment follow-up was reviewed and ACCEPTED for
offline behavior only.

- Accepted: the trusted stage anchor's ancestry is checked before resolution
  or open; manifest and member checks precede reads; member hashes are
  streamed.
- Focused 14 tests passed and the static check exited 0 (310 Python syntax
  files, 20 skills, 23 PowerShell passed, `failures: []`). Evidence:
  `artifacts/checks/2026-12-08_native-workspace-anchor-containment.log`
  lines 5–34.
- The receipt records no working-source SHA-256, so none is claimed here.
- No installed, live or atomic claim is made. The original recipe check
  remains required, and the controller bundle and its pins were not changed.

#### expert_placement working-source reserve refusal - separately scoped reviewer ACCEPT (2026-12-08)

The old pin row above is retained: `expert_placement.py` remains WITHHOLD under
manifest SHA-256
`2ccde37e650427d96d8670b5d7b47bb3d110f12ff2bf286cec2421eee41bab87`. A separate,
separately scoped GPT-6 Sol independent offline ACCEPT covers only the reserve
refusal fix; it lifts no prior withheld trial and approves no deployment.

- Receipt: `artifacts/checks/2026-12-08_expert-placement-reserve.log`.
- Pre-fix regression (tests added first, source still at the pin): 16 tests,
  4 failures and 1 error, exit 1. The primary assertion was
  `ValueError not raised`, and `choose` raised `KeyError: 'fits_ram_reserve'`.
- Final source readback from that receipt:
  `scripts/runtime/expert_placement.py`, SHA-256
  `af68e0f8b990764e9a3190f06cef9077b86cc19ff6463c66a7e3b34876703eaf`; test file
  `scripts/checks/test_expert_placement.py`, SHA-256
  `04f744b54bb697d4bff27bc1ec1c017867919e89522a069fce2e4d4267f02a3d`.
- Final checks: 17 tests passed, exit 0
  (`artifacts/checks/2026-12-08_expert-placement-unittest.log`), and
  `check_repository.py` exited 0 with 310 Python syntax files, 20 skills,
  23 PowerShell passed and `failures: []`
  (`artifacts/checks/2026-12-08_expert-placement-repository-check.log`).
- Offline `delivery_check`: ok, failures `[]`, check status 0; its recorded
  docsReason was that the owning record was outside the narrow edit scope,
  and this section is that record. Neither the tests nor that check were
  rerun here; the values above are exact readback from the receipt.
- Behaviour: an unmet GPU reserve (even at the reviewed maximum), or saved CPU
  experts plus the RAM reserve exceeding available RAM, is now refused with
  `ValueError` at `prepare`; the saved plan is neither transformed nor
  mutated. `choose` remains pure/diagnostic and reports `fits_ram_reserve`
  without raising. No-opt-in behaviour is unchanged: without
  `placement_capabilities`, `fit_plan` returns the plan object unchanged.
- Synthetic exact-boundary fixtures still fit and restore exactly (included in
  the 17 tests).
- Formatter drift is disclosed, not a provenance guarantee: the harness
  auto-formatter rewrote both edited Python files to a black/ruff-compatible
  style, so the SHA-256 values above are the exact formatted working-tree
  readback; the semantic diff is AST-normalized and unaffected by the style
  churn.
- Compatibility limitation: a plan fitted by the old code with
  `fits_gpu_reserve=False` is still refused by `restore()` (fail closed). An
  explicit valid legacy-record restore is now independently accepted in
  scope: an additional test uses a valid record produced by the pinned old
  module imported in isolation (it lacks `fits_ram_reserve`) and restores the
  exact original. Evidence:
  `artifacts/checks/2026-12-08_expert-placement-legacy-restore.log`
  lines 24-94: 18 tests, exit 0, runtime unchanged; the historical 17-test
  run above stands. GPT-6 Sol reviewed and ACCEPTs this regression only; it
  was not rerun here. Calibration and tensor completeness remain required,
  and the old pin stays WITHHOLD.
- No live, installed or bundle change: no weights/model, app, native, GPU,
  service, network, deployment or activation was used; the controller bundle
  and its pins were not changed.

#### expert_placement gate/up pair completeness - working source only, scoped completion (2026-12-08)

The old pin row above is retained: `expert_placement.py` remains WITHHOLD under
manifest SHA-256
`2ccde37e650427d96d8670b5d7b47bb3d110f12ff2bf286cec2421eee41bab87`. This is a
separate focused working-source note, not an extension of the reserve-refusal
ACCEPT above. A prior independent verdict returned CHANGES REQUESTED on
evidence, documentation and memory; that verdict stays historical readback.
The first reviewer re-review found the test and memory blockers resolved; the
latest GPT-6 Sol ACCEPT is specifically the final wording correction at
lines 724-733. The old pin stays WITHHOLD; no promotion, live or card claim.

- Cause: an observed one-sided layer was incorrectly treated as a complete
  pair, and repeated raw names silently overwrote. `_cached_layer_bytes` summed
  any matched `ffn_gate_exps`/`ffn_up_exps` tensor into a layer total and
  `choose` only checked that the layer key existed, so a layer carrying one
  side was accepted as complete and the projection used only the extent that
  was present; the synthetic pre-fix probe reported 0 moved bytes, not an
  understated value, and does not show that a nonexistent side ought to have
  been placed. Separately, `gguf_tensor_bytes` mapped tensor names to extents
  in a dict, so a duplicate GGUF tensor name overwrote the earlier extent
  (last one won).
- Working-source fix: exact complete pairs are now required and duplicate
  names are refused before fit/prepare. `gguf_tensor_bytes` raises on a
  repeated name (`scripts/runtime/expert_placement.py:135-136`), and
  `_cached_layer_bytes` records gate and up separately and raises before any
  fit/apply unless every observed expert layer has exactly one gate and one up
  tensor (`:142-161`). Complete pairs keep their exact summed bytes; `choose`,
  `prepare`, `restore` and `fit_plan` reserve logic are unchanged. Tests:
  `scripts/checks/test_expert_placement.py:393`
  (`test_incomplete_gate_up_pair_is_refused_before_fit`) and `:430`
  (`test_duplicate_expert_tensor_names_are_refused`).
- Original receipt:
  `artifacts/checks/2026-12-08_expert-placement-pair-completeness.log`
  (defect lines 14-52; results 64-75; hashes 98-103). Pre-fix, with the new
  tests against the unchanged source, two tests failed, exit 1
  (`ValueError not raised` for both).
- Verified focused run:
  `artifacts/checks/2026-12-08_expert-placement-pair-completeness-focused.log`
  - all 20 named tests ok, including both new tests (lines 13 and 15),
  `Ran 20 tests in 0.063s`, `OK`, exit 0 (lines 23-25).
- Verified full CPU suite:
  `artifacts/checks/2026-12-08_expert-placement-pair-completeness-full-cpu.log`
  - `Ran 842 tests in 280.685s`, `OK (skipped=33)`, `EXIT: 0` (lines 24-26,
  30). The log also carries harness stderr output (a `screen` usage error and
  ResourceWarnings) before that result.
- The original static `check_repository.py` result remains accepted evidence
  and was not rerun: exit 0 with 310 Python syntax files, 20 skills, 23
  PowerShell passed and `failures: []`.
- Exact readback from the original receipt, not recomputed here: final working
  tree `scripts/runtime/expert_placement.py`
  `FCE724AD8063E9CC98774B171810E4CA54184050EB8AB34E6EDA9F40FDAC7933` and
  `scripts/checks/test_expert_placement.py`
  `935FD9A3DE779C7EF64DAE34B7BBBE1C3748B711DA1D887F1B6C036981934ADD`; pre-edit
  source `AF68E0F8B990764E9A3190F06CEF9077B86CC19FF6463C66A7E3B34876703EAF`
  (the reserve-fix working source) and test file
  `E57C443484FF3F600C0E3A365ACB96C2B9316AB9623FBFE400DFD471AA47F84E`. The
  original receipt records the session model as SubQ Savant 1.4 Free
  (`opencode-go/subq-savant-1.4-free`).
- No actual calibration and no real model parser accuracy was measured; no
  live, installation, activation or bundle claim is made. The controller
  bundle and its pins were not changed. Memory is separate: its standalone
  delivery_check is command-unverified, while the separate code
  delivery_check returned ok; memory was not edited here.

#### expert_placement candidate-bound measurement audit (2026-12-08)

Read-only audit of the working-source placement path. It qualifies nothing, records no
owner authorization and does not lift the WITHHOLD above; independent review follows.

- Declaration: `runtime_plan` copies a profile's `placement_fit` object into
  `placement_capabilities` and only validates it
  (`scripts/runtime/guarded_qwen_backend.py:451-466`); `capabilities` checks the adapter
  id, integer `maximum_cpu_layers` and positive integer `static_gpu_bytes_at_saved`
  (`scripts/runtime/expert_placement.py:242-254`). These are declared integers, not
  measurements of the exact model footprint or maximum layers.
- Fit: only a declared, non-benchmark, untransformed plan fits
  (`guarded_qwen_backend.py:1309-1316`). One preflight `NativeTelemetry` sample
  (`:1322-1332`) feeds policy integers - `dedicated_vram_reserve_bytes` (1 GiB when
  absent, `:1319-1321`) and `physical_residency_headroom_bytes` (2 GiB when absent,
  `:1336-1341`). `fit_plan` derives free GPU as `gpu_total - gpu_dedicated` and subtracts
  saved CPU expert bytes from `available_ram` (`expert_placement.py:342-363`, `:356`,
  `:359`): no phase matching, baseline or peak, and the sample is adapter-wide, not
  model-only.
- Pins: the r3 manifest file hash is
  `EC1A5E37944571C4A8F7DD3EE4CF662A6E998168D7EE6F8D21D7730773933295` (Get-FileHash
  -LiteralPath, Algorithm SHA256), while the canonical fingerprint
  `2478114b327b4ceb640e7eac2fdf6a1e56b954c2ceb5bb32f00477ec38cc5a47`
  (`artifacts/checks/2026-12-08-controller-bundle-offline-r3/MANIFEST.json:30`; log
  lines 48, 211) is the sorted compact JSON with `manifest_sha256` omitted, recomputed
  by the second worker check below. r3 pins `expert_placement.py` at
  `2ccde37e650427d96d8670b5d7b47bb3d110f12ff2bf286cec2421eee41bab87` (10351 bytes,
  observed-current-source; `MANIFEST.json:133-137`, log lines 84-85, 247-248) and
  `guarded_qwen_backend.py` at
  `d9ee8a6b8d0e869005c07ab12800a39c9a8c004e24d6d22282350baf7e0915d9`
  (`MANIFEST.json:146-151`); the latter was read from the manifest and verified by the
  earlier r3 receipt lines 88 and 251, not rehashed in this audit. The read-only worker
  rehashed only these four paths - r3 manifest, r3 placement module, reviewed working
  placement source and test - and made one literal r4 lookup; no test was rerun. It
  exited 0, matched the r3 placement pin against working
  `fce724ad8063e9cc98774b171810e4ca54184050eb8ab34e6eda9f40fdac7933` and test
  `935fd9a3de779c7ef64dae34b7bbe1c3748b711da1d887f1b6c036981934add`, and reported
  only that exact r4 path absent. No bundle, descriptor or catalog pin binds the
  reviewed working bytes.

Read-only worker output, pasted verbatim (Get-FileHash -LiteralPath for four paths with
Algorithm SHA256, then literal Test-Path r4; PowerShell exit 0; not rerun):

```text
EC1A5E37944571C4A8F7DD3EE4CF662A6E998168D7EE6F8D21D7730773933295  artifacts/checks/2026-12-08-controller-bundle-offline-r3/MANIFEST.json
2CCDE37E650427D96D8670B5D7B47BB3D110F12FF2BF286CEC2421EEE41BAB87  artifacts/checks/2026-12-08-controller-bundle-offline-r3/expert_placement.py
FCE724AD8063E9CC98774B171810E4CA54184050EB8AB34E6EDA9F40FDAC7933  scripts/runtime/expert_placement.py
935FD9A3DE779C7EF64DAE34B7BBBE1C3748B711DA1D887F1B6C036981934ADD  scripts/checks/test_expert_placement.py
False  artifacts/checks/2026-12-08-controller-bundle-offline-r4
```

Second read-only worker output, pasted verbatim (piped Python to `python -B -`, sorting
compact JSON without `manifest_sha256`; PowerShell exit 0; not rerun):

```text
computed: 2478114b327b4ceb640e7eac2fdf6a1e56b954c2ceb5bb32f00477ec38cc5a47
declared: 2478114b327b4ceb640e7eac2fdf6a1e56b954c2ceb5bb32f00477ec38cc5a47
reviewed: 2478114b327b4ceb640e7eac2fdf6a1e56b954c2ceb5bb32f00477ec38cc5a47
PYTHON_EXIT: 0
```

- Opt-in and installed state: 0 mirrored profiles declare `placement_fit` (11 catalog
  model rows, 21 mirrored benchmark rows); 48 benchmark entries have no repository
  mirror, so their declarations are unavailable and installed files were not assessed
  (`artifacts/checks/2026-12-08_candidate-import-closure.log:235-241`).
- Existing tests and history are not candidate-bound measurement:
  `scripts/checks/test_expert_placement.py` is a synthetic-GGUF, CPU-only shape test
  (`:1`, `:16-41`, `:65-75`); the guard RAM fixture runs `work()` with synthetic
  telemetry and never reaches the fitter
  (`scripts/checks/test_guarded_qwen_backend.py:1217-1313`; `_start` calls it at
  `guarded_qwen_backend.py:1275`). The 2026-12-06 record is history - fixed CPU16 fast
  recipe against mapped adapter-wide peaks
  (`docs/operations/2026-12-06-fast-recipe-selected.md:5-10,25-30,45-51`;
  `docs/operations/2026-12-06-cybertiel-throughput-attribution.md:3-8,18-24,59-66`) -
  as are the earlier CPU16/17/18 splits
  (`docs/operations/2026-11-13-70tps-driver-recovery.md:67-68`); none loads a model
  through this adapter or attributes a peak to it.

Missing for any candidate-bound measurement, precisely: (1) exact declared
`static_gpu_bytes_at_saved` and `maximum_cpu_layers` tied to one exact model, profile,
executable and native bundle, with pins of the placement module bytes that produced
them; (2) a phase-matched GPU baseline and peak attributed to this model, not the whole
adapter; (3) measured RAM and reserve values for those same phases. The WITHHOLD stands
unchanged.

#### Supplemental startup and guarded-import evidence (2026-12-08)

The nine-test scope above is historical: it exercised 7 modules. This separate
supplemental record is independently ACCEPTED for offline startup and guarded
import evidence; it neither extends nor replaces that earlier result.

- Evidence: `artifacts/checks/2026-12-08_bundle-startup-guarded-imports.py`
  (driver) and
  `artifacts/checks/2026-12-08_bundle-startup-guarded-imports.log`.
- Coverage at log lines 342-366: phase counts are `main-startup` 7,
  `routing-load` 11 and `routing-load-fallback` 12; union 15, overlap with the
  prior seven 3, 12 additional, cumulative 19 of 34. Exact per-phase module
  names are at log lines 343-346.
  - Union of the new phases (15): `allocation_adapters`, `amd_windows`,
    `backend_updates`, `editable_model_profiles`, `generation_meter`,
    `guarded_qwen_backend`, `interactive_guard_settings`,
    `interactive_load_fallback`, `lmstudio_backend`, `model_controller`,
    `model_library`, `model_profile_versions`, `qwen36_allocation_guard`,
    `routing_backend`, `windows_memory_census` (log lines 337, 347).
  - Untested remainder (15): `agentic9b_models`, `agentic9b_runtime`,
    `bonsai_model`, `cybertiel_model`, `expert_placement`,
    `host_ram_comparison_policy`, `host_ram_generation`, `lmstudio_meter`,
    `native_allocation_runtime`, `native_log_observer`,
    `native_workspace_runtime`, `physical_residency`, `qwen4_runtime`,
    `qwopus_model`, `residency_policy` (log line 350).
- Driver and shell both exited 0 (`DRIVER_EXIT: 0`, `SHELL_EXIT: 0`; log lines
  364-366). The bundle was not mutated: all 34 member hashes and the three
  non-payload files are identical before and after (log lines 335-336), and the
  per-phase fixtures were removed (log lines 126, 207, 293).
- No sockets (new, bind or connect), no process launch and no device-library
  load occurred; the only recorded `dlopen` is `kernel32` (log lines 113-116,
  124, 194-197, 205, 280-283, 291).
- The `main-startup` phase is a synthetic startup boundary only: a synthetic
  catalog, key, ownership, profile and an injected server sentinel, with
  `select(load=False)` and no service or model (driver lines 8-13, 499-626;
  log line 125). The guarded constructor is a sentinel (driver line 684; log
  line 357). The fallback phase exercised the real invalid-declaration refusal
  and then synthetic cutoff plumbing only; the real selector success path,
  host RAM/commit sampling, a real model and full coverage were not exercised
  (driver lines 18-22, 694-745; log lines 359-360).
- A direct offline `delivery_check` on the receipt observed ok (not rerun
  here). This is not live, deployment or acceptance evidence.

#### Launcher-to-bundle handoff - synthetic offline probe (2026-12-08)

Accepted offline probe of the real guarded launcher handing the accepted
34-member bundle to a controller command. Synthetic only: no controller main,
process, network, device or installed read (log line 104).

- Evidence: `artifacts/checks/2026-12-08_launcher-bundle-offline.py` (driver,
  435 lines) and `artifacts/checks/2026-12-08_launcher-bundle-offline.log`
  (109 lines; launcher scenarios and result at lines 83-109).
- The driver reads `scripts/runtime/start_runtime.py` without editing it, and
  redirects only its source-declared install root (`root=pathlib.Path(r'...')`)
  to owned scratch through a `pathlib.Path` proxy. It captures
  `subprocess.Popen` instead of starting anything, denies sockets and runs the
  real launcher source with `runpy` (driver lines 7-18, 50-54, 92-105,
  217-267). The root redirection is a fixture seam: no production flag or
  source change was made or is claimed.
- Happy scenario: exactly one captured dispatch (log lines 83-84), with the
  exact command forwarding the synthetic catalog and no initial model:
  `<scratch>\candidate-0.1.75.2\control\python\python.exe -B -u
  <scratch>\runtime\controller-source\model_controller.py --catalog
  <scratch>\models.json`, and no `--initial-model` (log lines 85-86). Child
  stdin is `DEVNULL`, `close_fds=True`, `CREATE_NO_WINDOW`, and logs open under
  the redirected runtime (log lines 87-92). The captured child wrote no
  controller output (log line 93).
- One descriptor hash mismatch refuses before dispatch with the exact launcher
  error `RuntimeError('Deployed controller source differs:
  model_controller.py')`; no child and no receipt (log lines 94-96).
- A path escape (descriptor directory outside the runtime) refuses before
  dispatch with the exact launcher error
  `RuntimeError('Controller source deployment ownership differs')`; no child
  and no receipt (log lines 97-100).
- The controller entrypoint was never imported, no socket creation was
  attempted and no installed-root path access was observed (log lines
  101-103). Driver and shell both exited 0 (log lines 107, 109).
- Scratch: 110 files, 1,885,489 bytes removed after the run (log line 108).
- Not proven: an actual startup or controller execution, and the PowerShell
  helper or the deployed descriptor. This probe used a scratch descriptor
  fixture, and `Popen` was captured, never executed. No deployment, live or
  card transition is made by this record; the bundle remains an offline review
  object.

#### PowerShell launcher Serve handoff - synthetic offline probe (2026-12-08)

Accepted offline probe of the real `strata-latest.ps1` launcher's
`Start-StrataControllerIfOff` handoff and its Serve boundary, next to the
Python launcher handoff above. Synthetic only: no real controller, service,
network, CIM, model, GPU or installed/private path (log line 180).

- Evidence: `artifacts/checks/2026-12-08_powershell-launcher-offline.ps1`
  (driver, 870 lines) and
  `artifacts/checks/2026-12-08_powershell-launcher-offline.log` (185 lines).
- Accepted source: `scripts/runtime/strata-latest.ps1`,
  SHA-256 `8AE8D39C6D2250AEFC24794932DF3A2E6054A7BB00CF7E3EEECF40B6E5B733F7`,
  equal to the accepted package source (log lines 4-8). Verify receipt
  SHA-256: `955be87184938f029d030e183cc37e11707cbf22da9fb4933a38ab974053cbb3`
  (recorded, not recomputed here).
- Extraction is exact: the `Start-StrataControllerIfOff` AST extent is lines
  558-605; the Serve tail 606-615 is statement-aligned, and the requested
  606-614 slice contains the real `exit 0`; lines 471 and 477 are the exact
  health and header reads (log lines 9-23). Declared seams change only the
  install root, script root, mutex name and process call (1 + 3 lines), and
  the Serve block is verbatim with 0 changed lines (log lines 25-42). The
  executed prefix no longer names the production install root or mutex (log
  lines 44-45).
- Success (Serve when off): exactly one dispatch with argv exactly `-B` and
  the sibling `start_runtime.py`, no `--initial-model`, and only `/health`
  requests - no `/v1/load` or other request (log lines 53-63). Synthetic
  owner fields are asserted: the seven-field owner receipt (catalog, config,
  consumer, endCondition, pid, startUtc, version), pid 424242, startUtc equal
  to the CIM creation time, version 0.1.75.2, consumer and end condition (log
  lines 74-82); the child environment is synthetic and the API key value is
  withheld (log lines 68-73). The launch mutex is released, not abandoned,
  and all 14 process environment variables are restored (log lines 83-84).
- Launch failure (child nonzero): the exact error `Latest Strata background
  launch failed.`, no owner receipt, the failing child dispatched once, the
  launched pid never observed, no health wait, mutex free and all 14
  environment variables restored (log lines 87-95).
- Existing ready controller returns with no dispatch, no port query and no
  CIM query (log lines 97-103). A busy foreign port refuses with the exact
  busy-port error and no dispatch (log lines 105-110); another Strata model
  loaded refuses with the exact foreign-model error and no dispatch (log
  lines 112-116).
- Final independent acceptance of the path guards: the child checks the
  exact `artifacts/temp` parent, canonical path, ancestry reparse points and
  the ownership marker before any write; six negative roots are refused
  without disclosing the token, and their canaries are unchanged (log lines
  117-140). Parent foundation checks refuse a redirected temp, keep its
  canary unchanged, create a missing leaf as a real directory, reuse an
  existing validated temp and refuse an occupied leaf (log lines 141-145);
  an existing redirected serve leaf is rejected before mutation with its
  reason, no token disclosure and an unchanged canary (log lines 146-149).
  This is an ownership check, not a claim of race-proof atomicity (driver
  lines 513-515, 780-782).
- The Serve-boundary child is the only process started: a hidden,
  noninteractive Windows PowerShell interpreter, because the real `exit 0`
  can only be observed in a child interpreter (driver lines 23-27). It exited
  0 through the real exit statement with no stderr, one stdout line of
  unloaded synthetic health, one synthetic dispatch (`-B` plus the sibling
  path, no `--initial-model`), the owner receipt, no non-health request,
  three health reads, the mutex released before exit and the environment
  restored before exit (log lines 150-178).
- Driver and shell both exited 0 (log lines 184-185); an offline
  `delivery_check` on the fixture observed ok (not rerun here). Scratch: 35
  files, 13084 bytes removed (log line 182).
- Limits: the probe exercised no real Python, OS process, network or CIM
  side effect; it made no installed read or write and proved no load, live
  Serve, engine start or deployment. No live or full acceptance is claimed.

### Controller bundle r2 - offline review only (2026-12-08)

Independent **ACCEPT**, after clarification of the test count, applies only to
this isolated offline bundle. The canonical fingerprint in
`artifacts/checks/2026-12-08-controller-bundle-offline-r2/MANIFEST.json` is
`adbd0c76a3617f554d2f4afdb1c533ca01487fc1efaec5a37c1d589f16439509`.
The parent bundle and its manifest, fingerprint
`f370fe47d6511f2cb26304d6dfba2fae72b2c8470d5315741db138133c63971e`,
were preserved. The receipt
`artifacts/checks/2026-12-08_controller-bundle-offline-r2.log`
records the before-and-after checks (lines 10–50 and 377–501).

Exactly three of 34 files were replaced with the accepted working-source
bytes. These are the full replacement SHA-256 fingerprints from the r2 manifest:

| File | r2 SHA-256 |
| --- | --- |
| `editable_model_profiles.py` | `a623c53b1e202640dc562d6def533e1670196860242f6b5997744092d43594fc` |
| `model_controller.py` | `4e1ec47e152856e8344de951b3433c1b63838dac5b5b5980c2ef6b836f4724e6` |
| `native_log_observer.py` | `4600c8f52b69bcdcb75a15a891026cb05d5a0587eb636393b0733db0660d8c09` |

The other 31 files are byte-identical to the parent, including the
strict-retirement `benchmark_service.py` candidate
(`e574122c7daa2cb0dfecd9ef4317f9eab2a217b96a00171e7fa979d852b50433`).
The broad benchmark rewrite remains excluded (receipt lines 460–464).

- **19 tests passed across seven groups**: strict retirement (9), sampler
  loaded status (3), exact next-load revision for the same model (1), older
  history (1), copied-loader ordering (1), copied-loader contradictions (1),
  and adjacent copied-loader checks (3). There were no failures, errors or
  skips. All seven group exits, the overall exit and the shell exit were 0
  (receipt lines 162–351 and 515–527).
- The origin checks found 20 runtime modules imported from r2 by the end of
  the tests, with none from the working-tree runtime or installed root. The
  strict-retirement tests used the bundled `BenchmarkManager.prepare` and the
  copied-loader tests used the bundled `native_log_observer.py` (receipt lines
  181–194 and 352–375). Network use was limited to bounded synthetic loopback
  on `127.0.0.1`; the verifier accessed no installed files and spawned no
  subprocesses (receipt lines 502–512).
- The exact-revision and older-history fixtures used a declared short-path
  exception under the OS temp root to stay within Windows path-length limits.
  Both fixtures cleaned up after themselves, and the repository test sandbox
  was removed (receipt lines 219–229, 248–258 and 523). The offline
  `delivery_check` returned ok. Neither the tests nor that check were rerun
  for this record.

There is no deployment descriptor or catalog opt-in. This review does not
approve installation, activation or any trial, including a copied-model
trial. It proves no live behavior and does not accept the card. The parent's
per-module review dispositions and withheld scopes remain in force.

### Controller bundle r3 - offline review only (2026-12-08)

Independent **ACCEPT** applies only to this isolated offline bundle. The
canonical fingerprint in
`artifacts/checks/2026-12-08-controller-bundle-offline-r3/MANIFEST.json` is
`2478114b327b4ceb640e7eac2fdf6a1e56b954c2ceb5bb32f00477ec38cc5a47`.
The parent r2 bundle and its manifest, fingerprint
`adbd0c76a3617f554d2f4afdb1c533ca01487fc1efaec5a37c1d589f16439509`, were
unchanged.

Exactly one of the 34 files is a workspace delta, at full SHA-256
`a7f8a2260671f6fdcd5e0d41a18f1b62333ff6f3f9ea0fcb9de7b8e07241585a`; the other
33 are unchanged. The GPU file `fccb6…` is retained, and newer diagnostics
were excluded because of provenance.

- Receipt: `artifacts/checks/2026-12-08_controller-bundle-offline-r3.log`
  (lines 134, 191, 334 and 354–369).
- 14 bundled tests; the shell exited 0.
- The corrected note records byte pre/post. The audit observed opens,
  listings and ctypes only; no broader DLL claim is made.
- Five junction helpers were scratch-only and were cleaned up.
- The offline `delivery_check` returned ok. Neither the tests nor that check
  were rerun for this record.

No installed state is claimed, and no prior withheld trial is lifted. This
review does not approve installation, activation or any trial, including a
copied-model trial, and it proves no live behavior.

### Controller bundle r4 - offline review only (2026-12-14)

Independent **ACCEPT** applies only to this isolated offline bundle. It is a
side-by-side candidate revision; nothing was installed, activated or deployed.
Reviewer model: Muse Ember 1.1 Free (`opencode-go/muse-ember-1.1-free`).

- Parent r3 (`artifacts/checks/2026-12-08-controller-bundle-offline-r3`),
  canonical `2478114b327b4ceb640e7eac2fdf6a1e56b954c2ceb5bb32f00477ec38cc5a47`,
  manifest file SHA-256
  `ec1a5e37944571c4a8f7dd3ee4cf662a6e998168d7ee6f8d21d7730773933295`, was
  unchanged before and after the run.
- r4 canonical
  `464d24ea0924073893d48f288f071ac5a2d49103c51d92c46e0141175537e943`;
  manifest file SHA-256
  `7ddb49cf4e3e5aaa7a7561b2d6b70f3471e48db20c83536d5ddc5377d86c7e64`
  (17,600 bytes). Receipt:
  `artifacts/checks/2026-12-14_controller-bundle-offline-r4.log`; driver:
  `artifacts/checks/2026-12-14-controller-bundle-offline-r4/driver/verify_controller_bundle_r4.py`.
- Exactly two of the 34 members differ from r3; the other 32 are byte-identical:
  - `expert_placement.py`
    `2ccde37e…ab87` -> `fce724ad8063e9cc98774b171810e4ca54184050eb8ab34e6eda9f40fdac7933`
    (13,651 bytes), the reviewed working source (reserve refusal, saved CPU
    experts counted against the RAM reserve, gate/up pair completeness,
    duplicate tensor name refusal).
  - `windows_memory_census.py`
    `fccb6db1…5dae` -> `0b9a3c494fd6d4d6f76262f693181b5045d9ac11574d760fb945b8ab3f4cb4b1`
    (15,284 bytes), the accepted reconstruction from the r3 bytes. The
    differently formatted working-source file `0286be5d…` stays excluded.
- Focused bundled-bytes verification: `CensusContractTests` 16 and
  `test_expert_placement` 20 - **36/36 tests OK, shell exit 0**. Both modules
  were imported from the r4 directory and the tests bound those objects. No
  r3-unchanged suite was rerun.
- Audit: no file access under installed or model roots; the sole non-bundle
  repository helper pulled by the census test chain is `monitor_bootstrap`
  (test-helper import, not a controller member); one recorded
  `ctypes.dlopen` (`kernel32`). That classification covers only
  `ctypes.dlopen` events, not import-machinery or OS-loader DLLs. Owned sandbox
  removed.
- Withholding is not lifted: `prior_withholding_scopes_lifted` is false and the
  retained original withheld pins `native_allocation_runtime.py`
  (`eee98957…`) and `qwen36_allocation_guard.py` (`1f2099bf…`) are unchanged.
  `native_allocation_runtime.py` still lacks exact native RAM-gate evidence.
- Limits: offline synthetic tests only. No live controller, model, GPU, UI,
  benchmark or installation evidence; no deployment or card acceptance.
- Offline `delivery_check`: ok, no failures.

These are candidate inputs only. No module, manifest, package or profile above
is approved, and no build, install, launch or live action is claimed.

## Historical receipts (not current acceptance)

The entries below are the earlier record, kept for provenance. They are
explicitly historical: none of them qualifies the current scope.

### 1. Transition policy (Rust) - reviewer ACCEPT

- Standalone `rustc` exit 0 and the test executable exit 0; 15 tests passed.
- Evidence: `artifacts/engine-transition-rustc-test.log`.
- Independent reviewer: ACCEPT for the corrected isolated policy.

### 2. Exact Windows ownership (Rust) - reviewer ACCEPT, no memory proof

- Standalone `rustc` exit 0 and the test executable exit 0; 18 tests passed.
- Evidence: `artifacts/engine-ownership-rustc-test.log`.
- Independent reviewer: ACCEPT for the corrected ownership module only.
- No memory-release proof: process retirement is not evidence that RAM was
  released.

### 3. Managed Stop policy (Python) - superseded

- `python -B -m unittest discover -s scripts/checks -p 'test_official_owner_control.py'`
  printed `Ran 35 tests in 0.022s`, `OK`, `EXIT=0`.
- `python -B scripts/checks/check_repository.py` reported 308 Python,
  20 skills, 23 PowerShell, `failures: []`, `EXIT=0`.
- Superseded by later Stop receipts.

### 4. Windows synthetic owner-fd fixture

- `python -B scripts/checks/test_official_owner_pipe_contract.py -v` exited 0
  with 3 tests passed.
- Synthetic broker and a harmless child only; it does not qualify the
  installed runtime or an engine restart.

### 5. Engines page - 44 release tests, exit 0

- Release test suite exited 0 with 44 tests.
- Evidence: `artifacts/temp/engines-ui-cargo-test-20261208-sidebar-label.log`.

### 6. Controller Stop - 21 Rust tests and PowerShell pure fixture, exit 0

- 21 Rust tests exited 0; evidence
  `artifacts/controller-engine-rustc-test.log`.
- PowerShell pure fixture exited 0; evidence
  `artifacts/controller-stop-powershell-test.log`.
- At that time exact-instance stop remained unwired, the installed helper was
  unchanged, and validation-to-open and maintenance gaps remained.

### 7. Official Stop - 22 tests, exit 0, fail-closed refusal reviewed

- 22 tests exited 0; the fail-closed refusal was reviewed.
- No Stop was delivered: the installed fallback could not guarantee the exact
  instance.
- The trace notes contained no secrets.
- This superseded receipt 3 and is itself historical.

### 8. Gated native controller Stop + typed editor - 125 combined tests, exit 0

- The combined suite exited 0 with 125 tests.
- Native controller Stop is gated.
- Build/package evidence, distinct from the CPU unit-suite counts.
- Historical: no longer the newest package.

No credentials, auth tokens or local owner-state contents are recorded here.

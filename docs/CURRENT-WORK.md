# Current work

Updated 2026-12-10. Dated planning and operational state; evidence lives in the
records named. Historical checks and idle boundaries are not fresh observations.

## NVIDIA three-model planning — 2026-12-10

The source review and implementation plan are prepared for a documentation PR,
based on `99973fbc315334df80bb4b4acc368c28ff29ef25`. Target: GTX 1660 Ti
6 GB, 5900X, 16 GB DDR4 and SATA; drive medium and OS remain unconfirmed.
Selections: Qwen4 Compact with required Q4 PLE, Inkling 2 Mini SQ-10 and
Ornith 1.0 9B Q4_K_M. Add CUDA alongside the existing Vulkan/AMD choices;
preserve guard and lifecycle contracts.

- [Plan, source findings and acceptance gates](https://github.com/jtmb/interfence-engine/blob/docs/nvidia-1660ti-model-handoff-20261210/docs/planning/operations/2026-12-10-nvidia-1660ti-three-models.md)
- [Fresh-session handoff](https://github.com/jtmb/interfence-engine/blob/docs/nvidia-1660ti-model-handoff-20261210/docs/handoff/2026-12-10-nvidia-1660ti/HANDOFF.md)
- [Structured tracker: WP-01 through WP-08 are pending](https://github.com/jtmb/interfence-engine/blob/docs/nvidia-1660ti-model-handoff-20261210/docs/handoff/2026-12-10-nvidia-1660ti/plan.json)

No runtime source, catalog, binary or installed configuration changes are part
of this work. No weights, model loads, service restarts or hardware performance
tests were performed. First future implementation task: WP-01's offline
installation/capability records and pure compatibility fixtures.

## Closed 2026-12-06

- **Physical-RAM pacing gate** (card `mxbfrpz1-6-7xn6p2`): qualified offline,
  NOT deployed, live criterion not exercised.
  Record: `docs/operations/2026-12-06-physical-ram-pacing-gate.md`.

## Open

- **Five app cards** (parent `mxbrk36f-0-xljnqe`, 2026-12-08): underway, not
  complete.
- **Qwen4 official-row inventory**: the live model list was the sole inventory;
  the reviewed offline build passed 36 tests and the release package exited 0.
  No live Start and no screenshot; installed binaries unchanged. Record:
  `docs/operations/2026-12-08-qwen4-stopped-inventory.md`.
- **App capture dependency**: mock HTML at
  `docs/operations/2026-12-08-interfence-facelift-mock.html`. The browser opened
  it and switching Library at 2560×1440 worked, but capture was denied. No
  native proof; implementation requires design agreement.
- **Model profile editor**: native temperature editor accepted; 59 tests exit 0
  plus 28 controller tests. The typed sampler UI is now accepted in source for
  temperature, top-p, top-k and repeat penalty, each shown only when the
  controller declaration matches; all four controls are undeployed. Full locked
  Cargo passed 131 tests, exit 0
  (`artifacts/temp/engines-ui-working-set-full-cargo-test-20261208.log`), before
  the later Restart work, so it does not cover it; the offline Restart phase now
  records 146 passed, 1 real-loopback filtered, exit 0. No installed opt-in or
  load and no live proof. Memory note: `immutable-model-profile-revisions`.
  Record: `docs/operations/2026-12-08-model-profile-editor.md`.
- **Engine lifecycle controls**: engine page reviewed (44 tests); offline
  Restart accepted (146 passed, 1 real-loopback filtered, exit 0) with separate
  confirmation for the exact already-unloaded controller, trusted live proof of
  PID/start/image/argv/catalog listener identity, post-Serve peer rechecks, and
  a replacement that rejects the initial model; the status phrase is
  observed-only (no attribution, reservation or memory proof). Live switch and
  memory remain unresolved. The guarded Stop source is independently accepted;
  the working-set display shows only the last controller sample when it is
  finite and typed within a 1-second cap (it is not VRAM, not proof of memory
  release, and not live), and none of it is deployed. The older 125-test package
  is historical; the newest accepted offline package (7 files, EXE
  92222c2e…79aa0, offline delivery_check ok) reuses the 146 filtered release
  and post-Restart static receipts with no new unit or runtime test, and the
  Python status producer is not packaged. The 131-test locked run and the
  812-test CPU run remain separate. No deploy, native live or screenshot proof,
  no card acceptance; existing app EXEs are unchanged. Record:
  `docs/operations/2026-12-08-engine-lifecycle-controls.md`.
- **LM Studio control parity**: 19 + 22 rows reviewed; future priority is
  unapproved. Record: `docs/operations/2026-12-08-lm-studio-control-parity.md`.
- **Voice steer**: installed host read-only GETs exited 0, version 2.4.3; the
  exact public 2.4.3 code defaults steer, while the actual utterance is
  unobserved. Record:
  `docs/operations/2026-12-08-voice-steering-ownership.md`.
- **Candidate activation authorities**: still outstanding; no activation is
  authorised by this record.
- **Cold-boundary shader** (card `mxbfry0w-12-tp8e6m`). Blocked on: owner
  authority to install and qualify unqualified native bytes at an idle
  boundary. The fix is recovered and rebuilt, so "cannot be recovered" does not
  apply. Record: `docs/operations/2026-12-06-cybertiel-shader-provenance.md`.
- **Host-RAM matched comparison** (card `mxbfry12-18-oyjyur`). Blocked on: a
  qualified host-RAM candidate bundle (the profile's H: manifest is gone) plus
  an authorised model load. Its bounded synthetic path is already qualified
  (4/4 positions PASS at verified idle).
  Record: `docs/operations/2026-12-06-cybertiel-host-ram-comparison.md`.
- **Fast recipe** (card `mxbh6c50-1y-zrep6z`). Implemented and tested, inactive
  pending measured two-arm cutoffs and a controller deployment.
  Record: `docs/operations/2026-12-06-fast-recipe-selected.md`.

## Environment

- The 2026-12-06 PIDs and listeners are dated observations, not current idle
  evidence.
- The 2026-12-08 in-app browser connection was refused on 8082 and 8083; that
  does not establish machine idle.
- Do not start the controller without authority.

## Delegated

- Final repository check `python -B scripts/checks/check_repository.py` is
  delegated to general on the final files; it is not run concurrently.

## Non-blocking backlog

- 20 `source-changed` warnings across 13 pre-existing memory notes.
- `docs/operations/status.md` had stale claims; corrected 2026-12-06.


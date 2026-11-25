# Current handoff — interfence-engine (standalone)

Updated 2026-11-24. This repository is the standalone extraction of
`libs/interfence-engine` from the private `veyra-monorepo`
(commit `77dc53c86`, 2026-11-20). Provenance and byte-level inventory:
`docs/operations/2026-11-24-standalone-extraction.md`.

## State

- Source, runtime automation, benchmark/check tooling, vendored native snapshot,
  deploy snapshot and the native Windows app all live here; 7,161 of 7,168 files
  are byte-identical to the source component, 7 were adapted for standalone use.
- `app/` holds a working build of the Rust/egui app:
  `app/interfence-engine.exe`, SHA-256
  `D66906A125D7BAFF1A5F65A779AA007BDFA9AEA450BB1EAB0F5364D3DEC54780`
  (7,600,128 B), built from this folder on 2026-11-24 and launch-verified.
- `./build.ps1` rebuilds and repackages into `app/`; Cargo output stays in a temp
  target directory.
- Disposable build/benchmark output now goes to `artifacts/` inside the
  repository (`scripts/runtime/artifact_root.py`, override
  `INTERFENCE_ARTIFACT_ROOT`). No runtime path depends on an `H:` drive; `H:`
  survives only in dated evidence and frozen `deploy/` manifests.
- Repository memory root initialized (`MEMORY.md`, `docs/memory/`) with notes for
  the artifact root and the extraction provenance.
- Repository check passes: 287 Python files parse, 20 skills, 23 PowerShell files,
  no broken documentation links.

## Unchanged inherited state

The engine work itself was not modified by the move. The inherited objective,
diagnosis and next action are unchanged from `veyra-monorepo`'s handoff:

- **Active objective:** make the selected CyberTiel model load, answer and
  adapt/recover RAM and VRAM with the owner's normal applications left running,
  then improve decode first and prefill second without reducing quality or
  weakening guards.
- **Next action (inherited):** deploy `expert_placement.py` (27th module) plus the
  changed `guarded_qwen_backend.py` / `qwen36_allocation_guard.py` at an owned idle
  boundary, register the private profile as the host-RAM candidate with
  `placement_fit`, then run a matched B/A/A/B fresh-8K decode comparison.
- **Before any load:** check an owned idle boundary and a fresh DXGI LUID.

The installed runtime remains at `D:\Codex\strata`, models at
`F:\Strata-data\models`, and the shared controller on 8082 with one private
backend on 19082. Backend IDs and `STRATA_*` names are compatibility identities.

## Paused / do not resume unchanged

Benchmarks are paused. Earlier speed schedules remain stopped. Protected targets
are listed in `AGENTS.md`; never retry a refused delete or move through another
path.

# Standalone extraction of interfence-engine — 2026-11-24

Owner request: move just the interference (`interfence`) engine into
`~/OneDrive/Documents/repos/interfence-engine` and make sure the actual Windows
application is there as well.

## Source

| Field | Value |
| --- | --- |
| Repository | `jtmb/veyra-monorepo` (private) |
| Branch | `main` |
| Commit | `77dc53c86` — `docs(veyra): record Stage 6 acceptance state and handoff` |
| Commit date | 2026-11-20 15:37:15 -05:00 |
| Working tree | clean (`git status --porcelain` empty), checked in WSL at `/home/brajam/repos/veyra-monorepo` and in a Windows clone at `%TEMP%\opencode\veyra-mono-repo` |
| Extracted path | `libs/interfence-engine` |

## Inventory

| Measure | Value |
| --- | --- |
| Source files | 7,168 |
| Source bytes | 208,136,898 |
| Delivered files | 7,176 |
| Delivered bytes | 216,145,996 |

Per-file comparison against the source tree (SHA-256 per file, relative paths):

- 7,161 files byte-identical
- 0 files missing
- 7 files intentionally modified (standalone paths and build entry point):
  `.gitignore`, `AGENTS.md`, `Interfence Engine.cmd`, `README.md`,
  `docs/operations/interfence-engine.md`,
  `scripts/runtime/build-interfence-engine.ps1`,
  `scripts/runtime/interfence-engine/README.md`
- 8 files added: `build.ps1`, `app/interfence-engine.exe`,
  `app/interfence-engine.ico`, `app/README.md`, `app/assets/logo.svg`,
  `app/control/backend_updates.py`, `app/control/start_runtime.py`,
  `app/control/strata-latest.ps1`

No nested `.git` directory was copied, and no model weights, build directories,
caches or private runtime state were included beyond the tracked component.

## Windows application

The packaged app was rebuilt from the **delivered folder** (not copied from an
older install) so the binary provably corresponds to the source in this
repository.

```text
Toolchain   cargo 1.99.1 / rustc 1.99.1, MSVC x64 (VS 2022 Build Tools)
Command     ./build.ps1 -TargetDir %TEMP%\opencode\ie-target -Jobs 4
Result      Finished `release` profile [optimized] target(s) in 1m 24s (clean build)
Binary      app/interfence-engine.exe, 7,600,128 bytes
SHA-256     D66906A125D7BAFF1A5F65A779AA007BDFA9AEA450BB1EAB0F5364D3DEC54780
Packaged    app/interfence-engine.exe, app/interfence-engine.ico,
            app/README.md, app/assets/logo.svg, app/control/{strata-latest.ps1,
            start_runtime.py, backend_updates.py}
```

Launch check from the delivered path (2026-11-24):

```text
Start-Process app\interfence-engine.exe
after 7 s: HasExited=False  Responding=True  MainWindowTitle='interfence-engine'
          WorkingSet=146.8 MB
then Stop-Process: process gone
```

The app window opened and responded; it was closed by the check, not left
running. No model was loaded and no controller action was started.

## Checks

```text
python -B scripts/checks/check_repository.py
  python_syntax_files 287, skills 20, PowerShell syntax 23 passed, failures []

python -B -m unittest discover -s scripts/checks -p 'test_*.py'
  Ran 644 tests
  delivered folder : failures=1, errors=84, skipped=4
  source component : failures=1, errors=84, skipped=4
  failing test IDs : identical sets (Compare-Object empty)

cargo test --release --locked  (in scripts/runtime/interfence-engine)
  test result: ok. 21 passed; 0 failed
```

The 85 failing Python tests are pre-existing and environmental, not caused by the
move: the identical set fails in the untouched source component. They need the
compiled native runtime artifacts and the live installation (`D:\Codex\strata`)
that this folder does not ship; one of them,
`test_snapshot_check_matches_the_live_install_when_present`, deliberately compares
the deploy snapshot against that live install and reports drift.

## Decisions recorded during the move

1. **The monorepo copy is left in place.** `libs/interfence-engine` remains the
   historical upstream and the monorepo is recorded as monorepo-only since
   2026-11-15; deleting it would break the recorded layout and the sibling
   `apps/veyra` integration. This repository is the standalone working home.
2. **The release binary is tracked in `app/`.** The owner asked that the actual
   Windows application be present in the folder, so the built `.exe` and icon are
   committed rather than ignored as generic build output.
3. **Cargo output never lands in the repository.** `build.ps1` defaults to a temp
   target directory (`-TargetDir` / `CARGO_TARGET_DIR` override) so OneDrive does
   not sync multi-gigabyte build state.
4. **Portable build path.** The former build helper's hard-coded
   `D:\Codex\strata` output root is gone; the canonical builder is `./build.ps1`,
   which resolves `cargo` from `PATH`, `CARGO_HOME` or `%USERPROFILE%\.cargo\bin`
   and installs an optional minimal toolchain under `%LOCALAPPDATA%`. The
   historical helper path remains as a thin shim. The installed runtime at
   `D:\Codex\strata` and the model library at `F:\Strata-data` are unchanged and
   still referenced as compatibility identities, not as build targets.

## Follow-up, 2026-11-24 — no H: drive, artifacts in the repository

Owner direction: we are on Windows, remove H-drive dependencies, and artifacts
belong in an `artifacts` folder.

- **New root:** `scripts/runtime/artifact_root.py` resolves
  `<repository>/artifacts` (`owned_root()`), creates it on demand
  (`ensure_owned_root()`) and refuses paths outside it (`require_owned()`).
  `INTERFENCE_ARTIFACT_ROOT` overrides it for a test sandbox. `system_root()`
  replaces the hard-coded `C:` used by the storage-reserve checks.
- **Call sites updated (11 files):** `native_allocation_runtime.py`,
  `build_host_commit_admission.py`, `build_kv_cache_priority.py`,
  `build_kv_memory_priority.py`, `build_mtp_cold_boundary.py`,
  `build_sampler_backup_boundary.py`, `current_condition_coding.py`,
  `current_condition_native.py`, `preserve_vulkan_shader_bytes.py`,
  `verify_kv_memory_priority.py`, `verify_vulkan_buffer_packing.py`. Their
  refusal messages now name the repository artifact root instead of an "H stage".
- **No runtime H path remains.** `H:`/`/mnt/h` survives only in
  `docs/history/`, dated `docs/operations/` evidence and the frozen `deploy/`
  manifests, which are historical records never read at runtime.
- **72 ignored source files recovered.** The git-only extraction had silently
  dropped files excluded by the component's whitelist `.gitignore`: 47 C++
  fixtures/headers under `scripts/checks`, 21 patch headers under
  `scripts/runtime/patches`, and 4 upstream llama.cpp helpers. They were copied
  from the monorepo working tree on 2026-11-24; `test_request_launch` and three
  other modules had been erroring only because of that gap.
- **Focused tests after the change:** `test_native_fixture`,
  `test_native_allocation_runtime`, `test_preserve_vulkan_shader_bytes`,
  `test_current_condition_coding`, `test_current_condition_native`,
  `test_host_ram_observation`, `test_build_owned_output_limit`,
  `test_request_launch` — 55 tests, 0 failures. `check_repository.py` passes with
  288 Python files.
- **Full suite:** 644 tests, 1 failure and 28 errors, down from 1 failure and 84
  errors before the fixture recovery. Every remaining error is
  `qwen36_allocation_guard.GuardError` and needs the pinned deployment modules
  from the live `D:\Codex\strata` install; the failure is the live-install
  snapshot drift check. Both are environmental, not caused by this change.

# interfence-engine

Standalone home of the Strata inference engine: the Windows model runtime and
controller automation, model setup and research helpers, GPU/memory telemetry,
optimization plans, benchmark evidence — and the native Rust desktop app that
drives them.

This repository is a projection of `libs/interfence-engine` from the private
Veyra monorepo. It was extracted on 2026-11-24 so the engine can be maintained,
built and run without the rest of the monorepo. Provenance, exact source
revision, file counts and binary hashes are recorded in
[docs/operations/2026-11-24-standalone-extraction.md](docs/operations/2026-11-24-standalone-extraction.md).

## The Windows application

`app/` is a ready-to-run build of the native desktop workspace: saved model
profiles, guarded load/unload, live throughput and bounded engine/controller
logs. It is a Rust/egui application — not a WebView, an inference server or a
model downloader.

```text
app/interfence-engine.exe    Native app, embedded Windows icon
app/interfence-engine.ico    Multi-resolution desktop icon
app/README.md                Full operator guide
app/assets/logo.svg          Single geometry source for the icon and header
app/control/                 Guarded lifecycle launcher and pinned-source bridge
```

Launch it with `Interfence Engine.cmd`, `app/interfence-engine.exe`, or:

```powershell
./build.ps1          # optional: rebuild and repackage app/
```

The app talks to the existing shared controller on port 8082 and one private
backend on 19082. It requires that runtime plus the current-user
DPAPI-protected controller credential; it is deliberately bound to that
installation, not a generic launcher for arbitrary remote URLs. Opening it loads
a model only when a saved llama.cpp startup option is enabled; closing it never
unloads a model.

## Layout

```text
build.ps1                  Portable release build + packaging into app/
artifacts/                 Disposable build/benchmark output (untracked)
scripts/runtime/           Service, backends, model/bootstrap integration,
                           native build helpers and the app source tree
scripts/benchmarks/        Runners, analysis and frozen verifiers
scripts/checks/            CPU-only runtime/evidence checks
scripts/history/           Preserved historical source (never replay unreviewed)
native/                    Vendored patched llama.cpp source snapshot
deploy/                    Hash-pinned runtime snapshot and restore tooling
docs/                      Status, operation guides, benchmark evidence, memory
.agents/skills/            Strata-specific skills
```

`scripts/runtime/interfence-engine/` is the Cargo project for the desktop app.

## Requirements

- Windows 10/11 x64 with the existing Strata runtime at its install root
  (`D:\Codex\strata` by default on this machine) and models in `F:\Strata-data`.
  Backend IDs, install paths and `STRATA_*` protocol/env names are compatibility
  identities: do not rename them.
- Python 3.12 for the runtime/benchmark/check scripts.
- Rust stable with MSVC C++ build tools for rebuilding the app. `build.ps1`
  resolves `cargo` from `PATH`, `CARGO_HOME` or `%USERPROFILE%\.cargo\bin`, and
  can install a minimal toolchain under `%LOCALAPPDATA%\interfence-engine` with
  `-InstallRust`.

## Checks

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& python -B scripts/checks/check_repository.py
& python -B -m unittest discover -s scripts/checks -p 'test_*.py'
```

The repository check covers Python syntax, documentation links, PowerShell
syntax, skill front matter and frozen verifier/imported-source hashes.

Read [AGENTS.md](AGENTS.md) for working rules and standing owner decisions,
[docs/operations/usage.md](docs/operations/usage.md) for operation, and the
[benchmark protocol](docs/benchmarks/protocol.md) before accepting any speed
change. Every accepted TPS upgrade needs matched benchmarks and a tradeoff
report; benchmarks are currently paused.

## Boundaries

Hey Dummy plugins and provider adapters belong to the separate `hey-dummy`
project and are not part of this repository. No Hey Dummy plugin source exists
here, and none should be added.

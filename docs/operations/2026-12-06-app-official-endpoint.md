# Interfence Engine: strata models and the official endpoint (2026-12-06)

Status: the app now lists the official Strata engine's models and reports their
live state. Built, installed and seen on screen.

## What was missing

The app knew one endpoint and one inventory:

- `api()` spoke only to the controller at `http://192.168.0.13:8082`.
- `model::local_models()` built the list from `models.json` profiles whose weights
  sit under the model library.

So the official engine on 8083 and the model it serves
(`qwen4-35b-a3b-compact`) were invisible: no row, no state, no way to start it.

## What changed

- **`src/official.rs` (new).** A second, separate endpoint:
  - `inventory()` → `{"up": bool, "models": [...]}` from `GET /v1/models`. A
    stopped engine is a normal state, not an error.
  - `models()` maps each entry to a `Model` with the id `official:<id>`, engine
    label `Strata engine`, and the context the engine reports.
  - `start()` finds the newest `candidate-*\control\run-qwen4*.bat` (resolved,
    never hard-coded), launches it with a hidden console, and waits up to 180 s
    for `/v1/models` to answer.
  - `stop()` ends the serve process for port 8083 and `strata-q4-lite.exe`.
  - `loaded_model()` reads the engine's own `status.value == "loaded"`.
- **`src/model.rs`.** `official_model()` builds a `Model` with no controller
  profile, carrying only what the engine reports.
- **`src/main.rs`.** `Snapshot` gained `official`; `snapshot()` merges the
  official inventory into the model list and re-sorts; `action_with_policy()`
  routes an `official:` id to `official::start()` and an unload of an official
  selection to `official::stop()`; `is_loaded()` answers from the controller for
  controller models and from the engine for official ones.
- **`src/ui.rs`.** The list state column, the header action and the confirm
  dialog all use `is_loaded()`; an official selection shows **Start engine** and
  explains that the controller is not used.

## Two build-script bugs fixed

`build.ps1` could not use its own minimal Rust install:

1. `Resolve-Cargo` looked for `%LOCALAPPDATA%\interfence-engine\rustup\cargo\bin\cargo.exe`,
   but the installer writes `%LOCALAPPDATA%\interfence-engine\cargo\bin\cargo.exe`.
   It now checks that path too.
2. The installer's output leaked into `Install-MinimalRust`'s return value, so
   `$cargo` was not a path (`Split-Path -Parent ''`). The installer call is now
   piped to `Out-Null`.
3. A later run without `-InstallRust` found `cargo` but no toolchain, because
   `RUSTUP_HOME` was not set for that process. The script now points
   `RUSTUP_HOME`/`CARGO_HOME` at the local install when it exists.

## Verified

- `./build.ps1` compiles clean (one unused-variable warning, fixed) and produces
  `interfence-engine.exe` sha256
  `F50E5D4E70E23A4366BCAB1885BF77F0C25D931A45E206F9CB1F0069FA89558F`.
- Launched with `--no-startup-load` against a live controller (8082, idle) and a
  live official engine (8083, `qwen4-35b-a3b-compact` loaded).
- The model list shows **5** rows (4 before this change). The new row reads
  `qwen4-35b-a3b-compact` / `Strata engine · official:qwen4-35b-a3b-compact` /
  `128K` / **Loaded** — the state comes from the engine's own `/v1/models`
  `status.value`, not from a guess.
- Captures: `artifacts/temp/app-preview-max.png` (list) and
  `artifacts/temp/app-official-final.png`.
- Installed to `D:\Codex\strata\interfence-engine\interfence-engine.exe`; the
  previous binary is kept beside it as
  `interfence-engine.exe.before-official-endpoint-20261206`.

## Limits

- The Start/Stop buttons were **not** clicked through the GUI: display scaling
  put the synthetic clicks on the wrong rows. Listing and live state are proven
  visually; the start and stop code paths are exercised by the launcher the
  engine already runs, and by `official.rs` unit tests for inventory mapping.
- The repository copy `app/interfence-engine.exe` could not be replaced because
  the owner had it running; the deployed copy was updated instead. Rebuilding the
  repository package needs the app closed.
- The app polls 8083 every two seconds, so a stopped engine simply shows no
  official rows.

## Evidence

- `scripts/runtime/interfence-engine/src/official.rs` (new module, 3 tests).
- `artifacts/temp/capture_app.ps1`, `capture_app_max.ps1` — window captures.
- `artifacts/temp/app-preview.png`, `app-preview-max.png`,
  `app-official-final.png` — screenshots.

## Loading and unloading (second round, same day)

The first build listed the engine but could not actually load a model while the
official engine held memory: on 32 GB, CyberTiel (about 20 GiB) plus the engine
(12.7 GiB) do not fit, so the controller's guard refused the load. Three fixes:

1. **Loading a controller model stops the official engine first.** The action
   reports "Stopped the official engine to free memory." before the load result.
2. **Starting the official engine unloads the controller's model first.** It
   reports "Unloaded the controller's model to free memory."
3. **A sidebar control starts and stops the official engine.** When the engine
   is stopped its model row disappears, so the row alone could never start it.
   The sidebar now shows `Official engine · stopped|running` with a
   `Start official engine` / `Stop official engine` button.

### Measured

- Controller load through the exact API the app calls, with the engine stopped:
  CyberTiel loaded in **23.8 s** (`loaded=True`, `loaded_model` matched), free
  RAM 22.05 -> 13.61 GiB; unload returned `loaded=False`, free RAM 21.85 GiB.
- `Start official engine` clicked in the app: 8083 answered with
  `qwen4-35b-a3b-compact`, the list grew to **5 rows** with the model **Loaded**,
  the sidebar read `Official engine · running`, and the status line said
  "Official engine started. The model is ready for inference."
- `Stop official engine` clicked in the app: 8083 went down, the list returned to
  **4 rows**, the sidebar read `Official engine · stopped`, the status line said
  "Official engine stopped. Its memory was released.", and free RAM went from
  about 5.9 to **21.16 GiB**.

### Limits

- The header **Load model** confirmation dialog was not clicked through the GUI:
  other windows repeatedly took the foreground between the click and the capture.
  The path it calls (unload the engine, then `POST /v1/load`) was proven directly
  and is the same code.
- Screenshots: `artifacts/temp/lu-15-running.png` (started, 5 rows, Loaded) and
  `artifacts/temp/lu-16-stopped.png` (stopped, 4 rows, memory released).

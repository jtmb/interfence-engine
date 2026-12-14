# Running the LLMs on a new machine

This repository carries the engine source, the controller runtime source, a
hash-pinned deployment snapshot, the app source/build and the CPU checks. It does
**not** carry model payloads, the installed control app, the engine components or
secrets. Everything below comes from this repository's own documents.

## 2026-12-10: NVIDIA handoff planning

The steps below describe restoration of the existing Windows installation and
its layout. They are not a validated portable NVIDIA installer. The target for
James's father is a GTX 1660 Ti with 6 GB VRAM, a Ryzen 9 5900X,
16 GB RAM and SATA storage with no NVMe; the live qualification ran on Windows 11
Pro with a SATA SSD. The delivered model is Ornith 1.0 9B Q4_K_M through the
guarded llama.cpp CUDA route.

Use the [implementation plan](https://github.com/jtmb/interfence-engine/blob/main/docs/planning/operations/2026-12-10-nvidia-1660ti-three-models.md)
and [handoff checklist](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/HANDOFF.md)
for the portable setup, NVIDIA backend selection and target-machine
qualification. The live result is in the
[qualification record](https://github.com/jtmb/interfence-engine/blob/main/docs/operations/2026-12-10-nvidia-1660ti-qualification.md).

## What the repository carries

- **Engine and controller source** - `scripts/runtime/` (controller, backends,
  Qwen4/CyberTiel runtimes) and `scripts/runtime/interfence-engine/` (Rust/egui
  app source); `native/` is the vendored patched llama.cpp snapshot.
- **Deployment snapshot** - `deploy/` is a hash-pinned copy of the Strata control
  layer taken from `D:\Codex\strata`: controller modules, profile JSON, the model
  catalog (`models.json`; weight paths stay external), launch config and
  `manifest.json` (see `deploy/README.md`).
- **App** - `app/` holds the built `interfence-engine.exe`, the icon, assets and
  the guarded lifecycle launcher; rebuild/repackage with `./build.ps1`.
- **Checks** - `scripts/checks/` CPU-only repository and unit checks.

## What is NOT in git (and must not be added)

| Asset | Lives today | On the new machine |
| --- | --- | --- |
| Model weights, `.strata` packs, PLE/MTP GGUFs | `F:\Strata-data\models` (owned library) and `F:\Strata-data\strata` (e.g. `qwen4-35b-a3b\` pack + PLE GGUF) | Copy them. `*.gguf`, `*.safetensors` and `*.partial` are gitignored. LM Studio's `F:\models` is never used or modified by this loader. |
| Installed controller runtime and private state | `D:\Codex\strata` (control bundles `candidate-*`, `runtime\`, live profiles, `models.json`, logs, benchmarks, DPAPI key) | Restore the control layer from `deploy/` (below), then copy required non-secret external pieces. Provision the target account's credential separately as described below. |
| Control app bundle + its Python | `D:\Codex\strata\candidate-0.1.52\control\python\python.exe` (the interpreter the controller uses); the 0.1.75.2 bundle ships no `pip`/`ensurepip` | External prerequisite: copy the bundle, or reinstall it (UNKNOWN: the exact distribution source is not recorded here). |
| Official Strata engine components | `%LOCALAPPDATA%\Strata\components` (e.g. `shapes\q4_lite\engine\0.1.75.1-windows-x86_64-hip-rdna3`) | Reinstall with the documented `strata components install-file` route; `strata components engine` inventories them (`docs/operations/2026-12-06-qwen4-official-engine.md`). |
| OpenCode configuration | `~/.config/opencode/opencode.jsonc` (providers `strata` -> `http://192.168.0.13:8082/v1`, `strata-official` -> `http://127.0.0.1:8083/v1`), auth store / `STRATA_API_KEY`, skills, `docs/RULES.md` | Not in this repo. Copy or recreate it. The repo's `opencode.json` only points at `~/.config/opencode/docs/RULES.md` and `MEMORY.md`. |
| DPAPI controller/API key | `%LOCALAPPDATA%\Strata\uncensored-api-key.dpapi` (per the recovery record) | For a different Windows account, provision a fresh credential through supported setup and protect it with CurrentUser DPAPI for that account. Do not copy James's secret. The provisioning route is not yet documented here and must be established before handoff. The historical `docs/operations/2026-11-12-recovery.md` backup requirement concerns recovery of the original installation; it is not a cross-account provisioning procedure. |

`artifacts/` is disposable output and is also gitignored.

## Setup steps

1. Use Windows 10/11 x64. Install **Python 3.12** and, to rebuild the app, Rust
   stable with MSVC C++ build tools (`README.md`). No repository document lists a
   Node requirement for the runtime or checks - only the vendored llama.cpp UI
   docs mention Node.
2. Clone this repository, then run the checks with bytecode disabled:
   `$env:PYTHONDONTWRITEBYTECODE = '1'`;
   `python -B scripts/checks/check_repository.py` and
   `python -B -m unittest discover -s scripts/checks -p 'test_*.py'`.
3. Restore the controller install:
   `python -B scripts/runtime/restore_strata.py --target D:\Codex\strata`
   (add `--allow-existing` for a non-empty target; `--engine-source`,
   `--build-engine`, `--build-dir` and `--vulkan-sdk` are documented in
   `deploy/README.md`). Verify drift with
   `python -B scripts/runtime/snapshot_deployment.py --json`.
4. Copy the external payloads: weights/packs to `F:\Strata-data`, the control app
   bundle with its Python. For a different Windows account, provision a fresh
   per-user credential through supported setup before starting the controller;
   copying the original DPAPI blob does not provision the target identity. That
   setup route remains an unresolved handoff prerequisite. Reinstall the official engine
   components with `strata components install-file`, and configure the official
   Qwen4 model with the engine's `setup.py` (recorded in the Qwen4 documents).
5. Register the `strata` (and optionally `strata-official`) providers in
   `~/.config/opencode/opencode.jsonc`, then reload OpenCode. `modelID` must be
   the catalog id, and the controller `baseURL` must use the LAN address.
6. Start the controller with `.\strata-latest.ps1 -Action Serve` (then `Start`
   to load a model), or launch the app with `Interfence Engine.cmd` /
   `app/interfence-engine.exe`. The app needs the running controller and the
   DPAPI-protected credential; the official engine starts from its generated
   `run-qwen4-35b-a3b-compact.bat` in the 0.1.75.2 control folder.

## UNKNOWN on a new machine

- The exact source for reinstalling the Strata control app bundle and its Python.
- The supported first-run credential provisioning route for a different Windows
  account; a fresh per-user credential is required before controller startup.
- Whether the restored snapshot matches every live profile and launch file - use
  `snapshot_deployment.py --json` rather than assuming.
- Hardware fit: placements and speeds in the records were measured on this
  machine's RX 7900 XT (20 GB VRAM) and 32 GB RAM; another card is UNKNOWN.
- Any Node/OpenCode client version requirement (outside this repository).

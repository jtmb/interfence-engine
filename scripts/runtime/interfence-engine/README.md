<img src="assets/logo.svg" width="80" height="80" alt="interfence-engine I/E bridge mark">

# interfence-engine

**A native Windows workspace for your local inference engine.**

Select a saved model profile, watch engine throughput and read logs without
changing your runtime configuration. Built in Rust with egui; not a WebView,
another inference server or a model downloader.

## Get started

1. Open the **interfence-engine** desktop shortcut, or run
   `D:\Codex\strata\interfence-engine\interfence-engine.exe`.
2. If the controller is offline, choose **Start controller** to connect without
   loading a model. **Start & load** combines startup with an explicit load
   confirmation.
3. Select a model, inspect its profile and choose **Load model**.
   A loading overlay shows the observed backend stage and elapsed time; its bar
   animates without a guessed percentage when the backend cannot report one.
4. Send inference requests from your existing client. Ordinary monitoring sends no
   inference; only a separately confirmed benchmark starts app-managed generation.
5. Choose **Unload** when you want to free the resident model. Closing the app
    leaves the controller and model alone.

The existing idle policy also unloads an unused model after five minutes. This is
normal, not a failed load: choose **Load model** when you need it again.

The app requires the existing Windows Strata installation, reviewed model catalog
and current-user DPAPI-protected controller credential. It is deliberately bound
to that installation, not a generic launcher for arbitrary remote URLs.

## Your workspace

| View | Purpose |
| --- | --- |
| Model server | Loaded-model identity, throughput, context capacity and request activity |
| Model library | Search owned profiles by name, identifier or quantization |
| Backends | llama.cpp/Strata update checks, verified downloads, activation/rollback and opt-in startup |
| Memory guards | Persistent interactive memory limits, saved values and limits captured by the last load |
| Benchmarks | Explicit performance/quality runs, dataset setup, saved results, comparison bars and CSV/JSON copy |
| Inspector | Read actual quantization, cache, MTP, vision and thread settings |
| Logs | Filter, pause, follow and copy bounded engine/controller log tails |

The **selected** profile is your next choice; **loaded** identifies the model
actually resident in the engine. A confirmation keeps the exact model identifier
you chose, even if selection changes later.

### Memory guards

Open **Memory guards** to edit physical RAM/commit admission and stop thresholds,
dedicated GPU reserve, shared-GPU-growth limits and paging checks. Values use
decimal MB (1 MB = 1,000,000 bytes); the four RAM/commit defaults are **200 MB**.
GPU values may inherit the selected profile. Zero disables the corresponding
RAM/commit/dedicated-reserve threshold; shared-growth has its own enable switch.

Scroll down to **Save memory guards**, **Reload saved values**, **Restore 200 MB
defaults**, and the effective limits captured by the loaded model. Saving applies
on the **next load**, never reloads or interrupts the current model. These settings
are shared with OpenCode through the existing authenticated controller; benchmarks
keep separate rules. Hardware errors, valid telemetry and exact ownership/retirement
checks remain required. Settings persist under
`D:\Codex\strata\runtime\interactive-guard-settings.json`.

**Adaptive residency** keeps noncritical shared-GPU/paging changes from ejecting a
healthy interactive model. It learns stable shared-memory references and delays
new requests until headroom settles; active inference is not cancelled. Configure
the scheduling margin, settling duration and maximum request wait in Memory guards.
Benchmark rules stay strict. Real RAM/commit exhaustion and native/hardware errors
still stop safely. This is request scheduling, not hot GPU-layer/context resizing.
Long native logs are read incrementally rather than killing the model above8MiB.
See `docs/operations/2026-11-10-interactive-residency-repair.md` for evidence and the
separate commit-capacity blocker encountered when resuming the existing job.

Compatible reviewed runtimes now use **read-only file-backed CPU weights** instead
of private full-weight copies. Windows can adjust mapped-page residency while the
model runs, without changing weights, precision, context, caches or placement.
Memory guards shows the effective loading mode; the saved profile remains intact.
The live request GPU target adapts after measured healthy settling, with a visible
minimum; a small miss of the load-admission reserve no longer permanently blocks
execution. Admission/emergency limits remain separate from request scheduling.
Disk faults can increase latency under pressure. Unsupported runtimes keep their
saved allocation, with a reason. Benchmarks retain their original recipes. See
`docs/operations/2026-11-10-file-backed-residency.md` for the allocation correction
and actual acceptance evidence; the earlier manual-capacity advice is superseded.

Reviewed mapped backends also support **proactive physical residency**: a target
for free physical RAM and a minimum pageable-residency budget. Windows bounds only
the exact owned model process's pageable working set, with verified effective
limits shown in live feedback. This can increase faults/latency; it does not
reserve host RAM, reduce private commitment or change pagefiles/GPU layers/context.
The200MB RAM/commit emergencies still apply. Zero headroom target or disabling
adaptive residency disables this actuator on the next load; saved limits never
restart an active model. See `docs/operations/2026-11-10-proactive-physical-residency.md`
for actual deployment/acceptance, not a zero-stop guarantee.

### Keyboard and display

- **Ctrl+F:** focus search in the model library or current log view.
- **F5:** refresh controller status without loading anything.
- **Escape:** cancel load confirmation.
- **Double-click a model:** inspect its read-only settings.

The sidebar collapses and secondary columns adapt in smaller windows. The
workspace scrolls rather than overlapping controls at larger display scales. Profile
settings remain available through **Profile** when the inspector is hidden.

## Benchmarking

Open **Benchmarks** in the sidebar. Its saved-history charts use actual receipts,
not sample data. Summary cards show discovered compatible models, registered
suites and saved-result counts, without choosing a preferred model or family.

1. Choose a registered suite (currently **Generation performance**,
   **MMLU · generated answer**, or **GSM8K · exact answer**). Search and select owned
   compatible models, or **Select all compatible**. There is **no fixed model-count
   cap**. Unavailable entries have an expandable explanation rather than disappearing.
2. For MMLU/GSM8K, choose **Download & verify dataset** and review the confirmation.
   MMLU downloads3.5MB of test data plus a26.2MB pinned official PyArrow parser;
   GSM8K downloads0.75MB with no parser. Data/parser stay under
   `D:\Codex\strata\benchmark-data`. No inference starts during setup.
3. Unload any existing model yourself. **Run benchmark** then shows the exact
   models/suite/sample count for confirmation. An active model/request is never
   silently replaced. The shared controller is reserved until the job finishes.
4. Watch measured task progress, or **Cancel benchmark** to stop only this job
   and wait for verified retirement. The job unloads its own models afterward.
5. Compare decode/prefill, accuracy, first-token latency, cold-load time and peak
   dedicated VRAM. Filter by comparison group/model, click a bar for provenance/
   details, and copy comparison CSV or JSON.

Green means correct, red failed/incorrect, amber incomplete/cancelled, blue
speed-only. Raw decode includes reasoning and is **not correct-code throughput**.
Unavailable values are —, not zero. Suites, sample counts, protocol versions and
effective request parameters have separate comparison groups; historical coding
pilots remain explicitly unpaired. Model-specific history lives in isolated importers.

Quality tests are **sampled0-shot generated-answer screens**, not full leaderboard
scores or canonical5-shot/log-likelihood MMLU. MMLU checks the final choice;
GSM8K checks the final number. No generated Python is executed and HumanEval is
not included. Current suites allow1–10 performance repeats or1–100 questions/model.
Defaults are greedy/seed42, thinking requested when supported and an8192 output
cap reduced by a declared model output limit. Effective parameters are retained
per model. Explicit180s/request,1h/job and disk guards apply independently of model
count; the storage estimate grows with requested models/tasks. Existing model
precision/context/caches/defaults stay unchanged. Strict benchmark guards
are separate from interactive Memory guards. Results are screens, not automatic
profile qualification or promotion.

Models and capabilities are discovered from the controller catalog on each read.
New models on supported runtimes need no benchmark/UI edits. Extend protocols,
suites and history via `register_adapter`, `register_suite` and
`register_history_source`; a genuinely new backend also needs its runtime
implementation. Unsupported capabilities are reported, not simulated. Private
research variants and existing ownership restrictions remain separate.

The installed tab and CPU mocked integration (including12 models and late
registration) were checked; no real benchmark or dataset download was initiated.
See `docs/operations/2026-11-10-modular-benchmarks.md` for extension points/checks
and `docs/operations/2026-11-10-benchmark-workspace.md` for dataset pins/live gates.

## Readings mean what they say

- **Decode rate:** live engine-reported tokens/s during an active request.
- **Last decode / prefill:** the most recent timings found in that backend's
  engine log, not a fresh benchmark or a promise of future throughput.
- **Context capacity:** the loaded profile's capacity, or the selected profile's
  capacity when unloaded. It is not occupied input length.
- **Active requests:** the controller's reported activity, not a fabricated zero
  while disconnected.
- **—:** unavailable. Unknown metadata is not guessed.
- **Loading:** native milestones and elapsed time, not an estimated completion
  percentage. Readiness requires the backend's health confirmation. Switching
  remains locked until the controller finishes or safely stops the load.

Only models under **`F:\Strata-data\models`** are eligible for this loader.
LM Studio-managed profiles and files outside that library are excluded, both in
the offline app and the controller's list/load endpoints. GGUF remains supported
regardless of publisher when its independent copy is in the owned folder. LM
Studio's `F:\models` library and its settings remain untouched. Switching log
source reads that source once even while paused, then keeps it frozen.

## Backends and startup

Open **Backends** in the sidebar:

- **llama.cpp updater:** official Windows Vulkan x64 releases, including labelled
  nightly builds. Updates apply to standard profiles; patched CyberTiel/MTP
  runtimes stay pinned, rather than being silently replaced with stock builds.
- **Strata updater:** official Windows HIP RDNA3 engine releases for this host.
- **Check for updates → Download & verify → Activate update:** downloads are
  explicit, SHA-256 checked against publisher release metadata and extracted into
  side-by-side D: versions. Activation requires an unloaded controller, verifies
  saved CLI options and keeps rollback selection. It does not load a model or
  claim performance/quality qualification. Existing profile files are preserved.
- **Start llama.cpp on app startup:** off by default. Choose an exact owned model
  and enable it to start/load that backend when this app opens. The controller
  atomically skips this load if another model is already resident. Existing work
  and model selections are never replaced by startup loading.

Preferences stay under `D:\Codex\strata\interfence-engine\settings.json`; backend
updates/rollback receipts stay under `D:\Codex\strata\backend-updates`. Closing
the app still leaves the controller alone. The normal idle policy is unchanged.

## Safe by design

- All model actions use the existing authenticated controller and shared queue.
- Offline recovery packages the owned, mutex-protected `Serve` launcher; it does
  not launch a private model server or bypass process-ownership checks.
- Existing profiles, context, caches and memory guards remain authoritative.
- Active work and transitions disable model changes; the controller also checks
   races server-side.
- A new load can recover a verified, safely retired benign/resource failure without
  an extra manual reset. Original failure evidence is retained; no retry loop runs.
  Interrupted processes and unresolved hardware/unknown errors remain protected.
- Credentials stay in memory. Redirects and environment proxies are disabled.
  Authentication/identity failures do not trigger service startup.
- Displayed and copied bearer tokens are redacted. Logs remain local/private.

## Build

From the **repository root**, in Windows PowerShell:

```powershell
./build.ps1
```

`build.ps1` resolves `cargo` from `PATH`, `CARGO_HOME` or
`%USERPROFILE%\.cargo\bin`; use `-InstallRust` for a first, minimal toolchain
under `%LOCALAPPDATA%\interfence-engine` (the installer is SHA256-verified and
PATH is not changed globally). The Windows MSVC C++ build tools must be
available. Dependencies are pinned in `Cargo.lock`; builds use `--locked`.

Cargo output goes to the user temp directory (`-TargetDir` overrides it), never
into this repository, and the packaged result is written to `app/`:

```text
app/interfence-engine.exe    Native app, with embedded Windows icon
app/interfence-engine.ico    Multi-resolution desktop icon
app/README.md                This guide
app/assets/logo.svg          Editable vector source
app/control/strata-latest.ps1    Existing guarded lifecycle launcher
app/control/start_runtime.py     Existing pinned-source bridge
app/control/backend_updates.py   Verified, side-by-side backend update helper
```

The logo is an architectural **I/E monogram joined by one blue bridge**: the
guarded connection between operator and engine. `assets/logo.svg` is the single
geometry source. The dependency-free build script rasterizes it for the header,
window, executable and multi-resolution Windows icon; generated binaries are not
source assets.

### Focused tests

With the same toolchain resolution as `build.ps1`:

```powershell
cargo test --release --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml
```

Unit tests cover profile metadata, backend log routing and controller startup
decisions. They never load models or initialize the GPU. Native UI checks inspect
the real Windows app separately; none of these checks qualifies a TPS upgrade.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Controller not connected | Choose Start controller; hover the status strip for details |
| Authentication error | Restore the existing Windows protected credential; startup cannot repair it |
| Load refused or memory guard stops a model | Read the visible stop reason, Memory guards and Controller errors; do not repeatedly replay an unexplained failure |
| Action timed out | Refresh status before retrying; the controller may still be completing the action |
| No live rate | Send a request from your existing inference client |
| Model details missing | Inspect the saved profile; the UI intentionally shows unknown values as — |

Runtime operations and verification history are documented in
`docs/operations/interfence-engine.md` at the repository root.
## Memory guards and loading overlay delivered — 2026-11-10

The native controls and overlay are built, installed and visually inspected.
The earlier C: build-space blocker was resolved before the offline/locked release
build. The later retry-lockout repair passed14 Rust tests and a real recovery load:
ready in22.407 seconds, stable-ready45 seconds, then normal five-minute idle unload
without a retry latch. No generation or benchmark request was sent. Exact reviewed
Volsnap25 and vgc-service failures are retained as interactive warnings, not model
hardware failures; hardware/driver/unknown errors remain fatal. Successful external
retries clear stale guard banners without hiding unrelated app errors. See
`docs/operations/2026-11-10-cybertiel-retry-recovery.md` for evidence and limitations.

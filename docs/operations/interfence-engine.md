# interfence-engine

Small native Windows Rust interface for the existing Strata controller8082.
The [modular Benchmarking tab](2026-11-10-modular-benchmarks.md) now adds real saved
history, responsive comparison bars, speed/latency/memory metrics, MMLU/GSM8K
sampled quality screens and explicit run/cancel/download confirmation. Browsing
never starts inference or downloads; completed/failed/incomplete results remain
distinct, and incompatible suites/sample counts/protocols/effective request settings
are not charted together. Models/capabilities are discovered dynamically, with
search/select-all and explicit unavailable reasons; no fixed model-count cap or
preferred-model rules. Suite/protocol/history registries own extensions, not the UI.
The owner-requested [Memory guards page](2026-11-10-configurable-interactive-guards.md)
and [model-loading overlay](2026-11-10-cybertiel-load-progress.md) are built,
installed and visually inspected. The overlay shows observed backend milestones,
elapsed time and an indeterminate animated bar when native percentage is unknown.
RAM/commit admission/stop default to200MB; saved changes apply on the next load
without interrupting a resident model. The earlier build-space blocker is resolved.
The approved graphite/blue redesign is implemented natively: sidebar server,
library, logs and backends views, a visible read-only inspector and separated telemetry.
Offline mode browses the saved catalog and offers **Start controller** (unloaded)
or **Start & load** (explicit confirmation). Both reuse the existing mutex-protected
`strata-latest.ps1 -Action Serve` launcher, including its pinned CyberTiel source
manifest and ownership checks. No sample telemetry or preview profiles are used.
Dark model-library/server layout with load confirmation, unload, live engine TPS,
last prefill rate from engine logs, read-only profile details and searchable,
color-coded bounded log tails (engine/controller output/controller errors).

No model downloads or new inference server. Backend upgrades require explicit
download, verification and activation in **Backends**; custom guarded runtimes stay
pinned. Opening the app loads a model only when the owner has enabled its saved
llama.cpp startup option; closing it never unloads a model. Existing controller
queue, authentication and memory guards remain authoritative. Metrics show
unavailable instead of fabricated zero; prefill is explicitly a last log reading,
not a live measurement. The controller can be started directly from the app;
occupied ports and unrelated processes are preserved.

Build from the repository root in Windows PowerShell (generated output goes to
the user temp directory and the packaged app to `app/`):

```powershell
./build.ps1
```

Use `-InstallRust` only for a first, minimal toolchain installation under
`%LOCALAPPDATA%\interfence-engine`; PATH is not changed globally. Later builds
omit it. The executable is `app/interfence-engine.exe`.
Source is `scripts/runtime/interfence-engine`; Cargo.lock pins resolved crates.

## CyberTiel load repair and native controls — 2026-11-10

The later [retry-recovery repair](2026-11-10-cybertiel-retry-recovery.md) supersedes
the initial short ready snapshot below. An unrelated`vgc` service failure exposed
the permanent operator-review latch. The normal Load endpoint now recovers a
matching, safely retired benign/resource failure with evidence preserved; hardware/
unknown/native errors remain protected. Real recovery reached ready in22.407s and
stayed ready45s, then the unchanged300s idle policy unloaded normally with no latch.
The native app now clears stale guard banners after successful external retry and
does not label a normal unload as a failure.14 Rust tests pass; current app SHA256:
`f076be27527f9d1a331b66ff529803e138e125413c1ffc2afb239d42753edbe4`.
Final controller is idle/unloaded without an error; no inference was sent.

One real CyberTiel load-only check reached ready at about25 seconds and remained
ready for15.203 seconds afterward, with no generation or benchmark requests.
Connected MCP independently confirmed the model loaded/idle; it was left resident
for the owner. Native screenshots show the loading overlay, four200MB RAM/commit
controls, and disappearance of the overlay after readiness. Percentage is not
estimated from time/log dots/buffer sizes. Exact Volsnap25 storage errors are
recorded as interactive warnings, not mislabelled hardware failures; unknown,
hardware and driver errors still stop loading. Benchmark rules are unchanged.

C: had31.14GiB free before the D:-scoped release/locked/offline build.13 Rust tests
passed, plus188 CPU tests with one deliberate live-ownership skip (189 scheduled).
Repository checks passed108Python/20skills/22PowerShell. Installed app SHA256:
`d6150b226a2d4efbe178ac5416b9b6d9d2705f8ab8ce317f556ce62faf81d449`.
Original executable, activation/preservation receipts and native screenshots stay
under`D:\Codex\strata\model-setup\2026-11-10-cybertiel-load-progress-v1`.
See the [delivery record](2026-11-10-cybertiel-load-progress.md) for scope/limitations.

## Isolated library, updates and startup — 2026-11-09

Only registered native profiles under `F:\Strata-data\models` appear in the app
or controller list/load endpoints. LM Studio's `F:\models` files/settings are not
modified. Six native profiles are currently admitted; the eight copied model/
support files have independent, full SHA-256 verification receipts.

**Backends** offers llama.cpp Windows Vulkan x64 and Strata Windows HIP RDNA3
update checks, explicit verified downloads and unloaded-controller activation/
rollback. Official release hashes, safe extraction, CLI compatibility checks and
side-by-side installations preserve current profiles and rollback choices. Stock
llama.cpp updates apply only to standard profiles, not protected CyberTiel/MTP
builds. No engine upgrade or new performance qualification was performed.

**Start llama.cpp on app startup** is saved and off by default. Choose an exact
owned llama.cpp model before enabling it. The controller rechecks under its queue
lock and refuses startup replacement of an already-loaded model. This setting
does not enable Windows login startup or replay interrupted user builds.

See [delivery, checks and private receipt locations](2026-11-09-model-library-backends.md).

Uses the existing current-user DPAPI key in memory, never config/argv/logs.
Requests go only to the existing fixed controller address; redirects are disabled.
No raw keys shown in the interface. Logs are local/private; bearer text is redacted.
Model changes are disabled during observed active work/loading; offline recovery
remains available. The controller
also enforces races server-side. No benchmark or profile promotion is implied.

## Delivery — 2026-11-08

Windows x64 release built with Rust1.99.1. Opened the delivered executable,
confirmed a responsive window, authenticated model catalog/status and real local
engine-log rendering, then inspected the actual screenshot. Fixed the metric-row
spacing and rebuilt. The window remains open. No model loading/unloading or
generation was exercised for this interface-only pass; those buttons use the
existing authenticated controller endpoints. No engine/profile/guard was edited.

Build/UI receipt, screenshot and executable SHA256 are under the output directory.
Removed1,201 dedicated release intermediate files (456.5MiB) with Cargo clean
after copying the standalone executable; retained Rust/registry dependencies for
rebuilding, Cargo.lock, source and UI evidence. No unrelated outputs were removed.

## Recovery and polish fix — 2026-11-08

The stopped controller previously left Load permanently disabled. The app now
packages the existing owned launcher under `interfence-engine/control/` and offers
explicit unloaded startup and confirmed startup-plus-load. It disables proxies
and redirects for credential-bound requests, validates controller identity and
checks the returned model/load state. Startup refuses occupied or unowned services;
load/unload still use the shared controller queue and its unchanged guards.

The native layout now uses fixed model columns, drawn line icons, bounded text,
search, log copy/filter/follow, visible focus states and 90–150% UI zoom. The
inspector reads actual profile metadata, including `--spec-draft-n-max` for
CyberTiel's MTP depth, and fits cache/MTP/vision details at normal window size.

The final Windows release built without warnings. The native app was inspected
offline and connected; authenticated status confirmed CyberTiel loaded, no
transition/error, and the `cpu26-mtp3-gpuvision-v1` guard ready. Its original
profile SHA256 still matches the catalog. No inference/benchmark requests were
sent, and the model was left loaded after the observed user load rather than
unloaded for another test. Repository checks, the existing analysis tests and
focused Rust metadata tests passed. Native captures and the sanitized lifecycle
receipt remain private under the app's `preview-state/` directory. This is not a
Monitor-browser or new TPS qualification.

## Branding and bug-hunting pass — 2026-11-08

The app now has a dedicated [README](../../scripts/runtime/interfence-engine/README.md)
and an editable SVG I/E bridge mark. One SVG geometry source generates the header
texture, native window icon, embedded executable resource and multi-resolution
desktop icon, without adding image-rendering dependencies. The package includes
the README and SVG; the existing desktop shortcut uses the generated ICO.

This pass fixes model confirmation retargeting, authentication errors being treated
as stopped-service errors, incorrect cross-backend log fallback, stale source
switches while paused, missing-profile engine labels and guessed vision precision.
Responsive navigation, adaptive columns, a scrollable workspace, ellipsis clipping,
Ctrl+F/F5/Escape and visible loaded-model identity improve small-window/zoom use.

Focused CPU-only Rust checks cover startup decisions, metadata/log routing,
confirmation identity and header spacing at normal, minimum and effective
150%-zoom dimensions. The real Windows window was inspected at normal and minimum
sizes, and its embedded icon was extracted and verified. Repository checks and
the existing analysis tests passed. Existing live inference was left running;
this pass sent no generation, load, unload or service-restart request.

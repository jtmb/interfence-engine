# Isolated model library and native backend controls — 2026-11-09

## Delivered behavior

- Our library is `F:\Strata-data\models`; LM Studio keeps `F:\models` and its
  settings. Eight independent model/support copies, **89,615,210,464 bytes**, were
  fully SHA-256 verified before catalog activation. Originals were not moved,
  deleted or linked. Historical acquisition/profile evidence remains intact.
- Offline native loading and authenticated controller listing/loading enforce the
  owned folder and native engine policy. Six registered native profiles are
  visible. Compatible GGUF files are not excluded by publisher, but placing a file
  in the folder does not automatically register a model/profile.
- **Backends** provides separate llama.cpp Windows Vulkan x64 and Strata Windows
  HIP RDNA3 updaters. Check, download/verify and activation are separate actions.
  Official HTTPS metadata and published SHA-256 values are required; extraction
  refuses escaping paths/links and has an expanded-size limit. Failed download
  stages are retained separately, allowing a new explicit retry.
- Updates install side by side under `D:\Codex\strata\backend-updates`. Activation
  is queued, requires an unloaded model, verifies installed files and checks
  saved CLI options using `--help`. Rollback retains the preceding selection.
  Original profiles are not rewritten by backend selection.
- Stock llama.cpp updates affect **standard profiles only**. Patched guarded
  CyberTiel/MTP runtimes remain pinned; silently replacing them would lose their
  qualified runtime behavior.
- **Start llama.cpp on app startup** is saved, off by default and tied to an exact
  owned llama.cpp model. An atomic controller `only_if_unloaded` check preserves
  resident models/work. It does not enable Windows login startup.

The completed interface/branding and removal of header zoom controls are
preserved. Managed interactive physical-RAM cutoff remains **200,000,000 bytes**;
other resource protections and benchmark thresholds are unchanged.

## Activation and evidence

The installed app is `D:\Codex\strata\interfence-engine\interfence-engine.exe`.
Final executable SHA-256:
`646515a004e2960749086ef5f4533cac9f2b14311de86d726980051c24b2d6a9`.
Its packaged `control/backend_updates.py`, lifecycle helpers and active controller
deployment were compared byte for byte with monorepo source. The descriptor
`D:\Codex\strata\runtime\controller-source.json` selects
`model-library-updaters-final-2026-11-09` with fourteen verified Python files.
Earlier source deployments and descriptor backups remain rollback evidence.

Private receipts:

- `D:\Codex\strata\model-library\2026-11-09-isolation\`: asset hashes, catalog
  before/after identity and activation receipt.
- `D:\Codex\strata\interfence-engine\preview-state\2026-11-09-*`: package and
  process ownership, native-window capture, preservation/check/cleanup receipts.
- App rollback executable: `preview-state/interfence-engine-before-2026-11-09.exe`.

The real 1320×860 native Backends page was inspected with startup unchecked and
both updater sections visible. A window-only capture avoids disturbing another
foreground window. Both packaged **Check for updates** controls succeeded; the
final native page showed llama.cpp **b12230** (nightly) and Strata **v0.2.13**.
Release versions are discovered dynamically, not pinned to this report. Backend
checks use the installed Python's `certifi` bundle in addition to its system store;
certificate verification was not bypassed.

## Verification and boundaries

- Final Python suite: **126 passed, one skipped** out of 127. The first complete
  attempt refused the native nested-Job fixture because the live controller held
  its production ownership mutex; no fixture child started. The rerun explicitly
  skipped that one fixture rather than stopping the controller for a test.
- Veyra controller adapter checks: **10 passed**.
- Rust CPU-only checks: **10 passed**, including scrolling release details/status
  into view at normal, minimum and effective 150%-zoom window dimensions.
- Repository check: 88 Python syntax files, 20 skills, 22 PowerShell files;
  no failures, including current documentation links and frozen verifiers.
- Updater fixtures cover publisher hashes, extraction traversal refusal, modified
  payload rejection, explicit failed-download retry, rollback, protected runtime
  pinning, CLI compatibility and startup/update refusal with a resident model.
- Final controller observation: connected, unloaded, zero in-flight requests.
  Original copied-file sizes/mtimes and distinct file identities were rechecked;
  LM Studio still points to `F:\models`. Full model hashes use the completed
  acquisition/isolation receipts, not a redundant 89 GB final reread.

No real backend package was downloaded/activated, no opt-in startup load was
enabled, and no inference, benchmark or interrupted-build replay was performed
for this feature delivery. Fixture success and release checks do not qualify an
engine's model compatibility, quality, throughput or near-128K performance.
Monitor-browser readiness and earlier native handoff/compaction acceptance remain
separate, unqualified gates. Nothing was committed, pushed or published.

## Generated-output reconciliation

After the final build/tests and package replacement, Cargo removed **1,226
inactive generated release files, 495,597,032 bytes (472.6 MiB)** from the dedicated
`D:\Codex\strata\interfence-engine\target\release` tree. Exact child paths, byte
counts, regeneration command and protected before/after hashes are in
`preview-state/2026-11-09-build-cleanup.json`. No running command referenced the
target tree; the installed executable was an independent verified copy.

Retained the installed responding app, rollback executable, source/Cargo.lock,
D-scoped Rust toolchain/dependency cache, all source deployment/rollback receipts,
model data, LM Studio originals/settings and safety-protected historical fixtures.
No protected fixture cleanup or unrelated runtime retirement was retried.

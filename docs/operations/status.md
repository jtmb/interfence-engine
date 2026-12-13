# interfence-engine status

Full prior status log (verbatim, through 2026-11-15):
`../history/history-2026-11-15-status-log.md`. Current goal, evidence and next
action live in the root `HANDOFF.md`.

## Qwen4-35B-A3B hybrid MoE (IHM, MOD-05) — 2026-12-12

Qwen4-35B-A3B UD-IQ1_S runs through the controller and OpenCode on the GTX 1660
Ti / 16 GB machine at 131,072 context with thinking on. It uses a native
llama.cpp build with file-mapped host experts and owned residency, and its
model files are on the D: SSD.

- Decode: 33.91 and 35.55 tok/s in the predeclared AB/BA at 4.9K.
- About 120K filled context: 121,037 tokens at 31.32 tok/s through OpenCode,
  correct.

This supersedes the "Qwen4 Compact removed" note below for this separate route.
Details and limits: root `HANDOFF.md` and
[the IHM qualification record](https://github.com/jtmb/interfence-engine/blob/main/docs/benchmarks/results/2026-12-12_ihm-qualification.md).

## NVIDIA Ornith delivery — 2026-12-10

NVIDIA/CUDA support was delivered for a GTX 1660 Ti / 6 GB, 5900X, 16 GB DDR4
and SATA machine. The offered model is **Ornith 1.0 9B Q4_K_M at 131,072 tokens
(a thinking model)**, one at a time through the guarded llama.cpp CUDA (MMQ build) route. Qwen4-35B-A3B Compact was re-added at the owner's request via the official Strata engine, measured 2.1 tok/s decode at 131,072 context here, and removed again the same day as not acceptable (provider entry and candidate copy deleted; weights retained).
Granite 4.0 H Tiny was removed at the owner's request because it has no
thinking/reasoning channel (its 72.34 tok/s at 124,061 filled tokens stay in the
record as history). The owner removed Inkling 2 Mini SQ-10 and Qwen4 Compact after
they measured 12.9-14.9 and 2.3-6.3 tok/s; their history stays in the
[qualification record](https://github.com/jtmb/interfence-engine/blob/main/docs/operations/2026-12-10-nvidia-1660ti-qualification.md).
The [plan](https://github.com/jtmb/interfence-engine/blob/main/docs/planning/operations/2026-12-10-nvidia-1660ti-three-models.md),
[handoff](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/HANDOFF.md)
and [tracker](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/plan.json)
carry the implementation, test and live-qualification evidence. No current
listener or idle state was observed after the trials; every model was retired.

## Previous operational record — 2026-12-06

- **CyberTiel live control and same-engine second request (2026-12-06).** Owner
  authorised a live load. The machine was verified idle first. On the installed
  fast unmapped profile (pin `cf01631f…`) the frozen 8K request measured **67.205
  tok/s** decode and **544.6 tok/s** prefill, 1.40x / 2.11x the adaptive mapped
  48.103 / 258.199, and still stopped at the 8,192 cap with 28,813 reasoning
  characters and no code - the same reasoning length as the mapped run, so the cap
  is not a load-mode effect. Both 8K positions are invalid benchmark positions.
  A second fresh load then ran the frozen 8K and frozen 12K back to back: the
  **12K request stopped naturally with code that passes the oracle**, 69.441 tok/s
  decode, 531.2 prefill, independent 600-case oracle exit 0, all three context
  keys in order (the three-constant and no-markdown instructions were ignored,
  which is recorded). Both bodies disable prompt caching, so the zero reused
  prefix is forced by the request.
  Guards (`9f5ab0cc…`), protected files and retirement were unchanged; the guard
  waited for GPU headroom and adapted its request target twice on its own. The
  preserved `qwen-managed-admission.json` was left untouched. This session did
  not repeat the four synthetic GPU checks while another session owned that work.
  Record: [2026-12-06 CyberTiel frozen 8K live control](2026-12-06-cybertiel-frozen-8k-live-control.md).
- CyberTiel loads and answers again. Its pinned native allocation bundle was
  rebuilt on `D:\Codex\strata\native-allocation\mtp-cold-boundary-v1` (manifest
  sha256 `b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9`) after
  the H: artifact tree it referenced was cleaned. The adapter is
  `vulkan-host-commit-admission-v1` (changed member `ggml-vulkan.dll`). The
  cold-boundary MTP fix is **not active**: the shipped shader source revision has
  since been identified (b11988, SDK 1.4.357.0), but the rebuilt candidate is
  `UNQUALIFIED_NOT_INSTALLED` and installing unqualified native bytes needs its
  own authority, so the installed bundle still carries the admission-only adapter.
  The controller runtime defaults its owned root to that
  D: path, and the interactive CyberTiel path reads no H:.
- Load 2026-12-06 00:30: 46.0 s wall (38.4 s native), 131072 context, KV Q8_0,
  MTP depth 3, threads 10, host-commit admission active, guard state `ready`.
  Smoke request answered in 4.3 s (199 prompt / 25 completion tokens).
- The app is renamed Interfence Engine, rebuilt, and installed to
  `D:\Codex\strata\interfence-engine`.
- Three models were retired by owner instruction: three catalog entries removed
  and 95.62 GB of weights deleted; `models.json` defaults to CyberTiel.
- **Qwen4-35B-A3B installed (2026-12-06).** Q4_K_M, hash-verified, on llama.cpp
  b13024 Vulkan: 48.8 tok/s decode and 260 tok/s prefill on a short code reply,
  38.4 tok/s over a 22,639-token OpenCode prompt; tools work; OpenCode model
  `strata/qwen4`. The PLE table must stay resident or prefill falls to 9-19
  tok/s, and the separate MTP sidecar is a net loss (22.6 tok/s with it).
  Experts use CyberTiel's `--override-tensor` pattern. Needs ~15.5 GiB RAM; one
  request was stopped by the interactive guard at 172 MB available before idle
  working sets were trimmed.
  Record: [2026-12-06 Qwen4 install](2026-12-06-qwen4-install.md).
- **Qwen4 now also runs on the official Strata engine, about 3x faster, opt-in (2026-12-06).**
  The engine component folder had been empty, so everything ran through
  llama.cpp. Installed `q4_lite 0.1.75.1` (hip, rdna3) and the split official
  Compact build (`.strata` pack + separate PLE-Q4 GGUF) on port 8083: 145.6 tok/s
  decode and 433 tok/s prefill short, 143.8 tok/s decode on a 21,210-token prompt,
  22,693 tokens end to end in 14.3 s through OpenCode. Listed as
  `strata-official/qwen4-official`. It is a second serve stack, mutually
  exclusive in RAM with the 8082 controller, and an opt-in experiment: the
  single-controller rule forbids it and the owner has not authorised an
  exception. The long comparison is approximate (different prompt, MTP on here
  versus off on llama.cpp).
  Record: [2026-12-06 Qwen4 official engine](2026-12-06-qwen4-official-engine.md).
- **Uncensored Qwen4 downloaded, then removed at the owner's request (2026-12-06).** 271 abliterated
  Qwen4 repos exist; took `IceKnight/...-OBLITERATED-GGUF` `--no-ple` Q4_K_XL
  (23.66 GiB, sha256 verified, 911 tensors, `blk.40` MTP intact). The official
  engine refuses it (`Invalid .strata magic`); llama.cpp b13024 loads it with
  `--ple` at 25.47 tok/s decode / 56.58 prefill, untuned with a 5 GiB host spill.
  The owner decided uncensored is not needed and the 23.66 GiB file was deleted.
  Record: [2026-12-06 Qwen4 uncensored](2026-12-06-qwen4-uncensored.md).
- **The llama.cpp Qwen4 path is retired (2026-12-06).** Owner removed
  `Qwen4 35B A3B - Q4_K_M (128K)`; catalog 12 -> 11, profile and 33.12 GiB of
  weights deleted (F: 493.00 -> 526.11 GiB), deployment snapshot re-captured
  to `status: match`, `strata/qwen4` removed from OpenCode.
  Receipt: `D:\Codex\strata\evidence\2026-12-06-model-retirement-qwen4-llamacpp.json`.
- **App lists the official engine and its models (2026-12-06).** New
  `src/official.rs` adds the 8083 endpoint: inventory, live loaded state, hidden
  start from the newest `run-qwen4*.bat`, stop. The list went from 4 to 5 rows;
  `qwen4-35b-a3b-compact` shows as `Strata engine · official:…` and **Loaded**.
  Three `build.ps1` Rust-discovery bugs fixed. Built sha256 `F50E5D4E…`,
  installed to `D:\Codex\strata\interfence-engine`.
  Loading/unloading now works: a controller load stops the official engine first
  (CyberTiel 23.8 s), starting the official engine unloads the controller's model
  first, and a sidebar Start/Stop control works while the engine is stopped.
  Record: [2026-12-06 app official endpoint](2026-12-06-app-official-endpoint.md).
- **Uncensored Ornith added (2026-12-06).** `OBLITERATUS/Ornith-1.5-9B-OBLITERATED`
  Q8_0 has 442 tensors including the `blk.32` MTP block and measured 122.31 tok/s
  on a short code reply with MTP-3. The junafinity build lacked the MTP block
  (427 tensors) and ran at 65.3 tok/s. OpenCode: `strata/ornith-uncensored`.
  Two old models were deleted (29.66 GiB). Record:
  [2026-12-06 Ornith uncensored](2026-12-06-ornith-uncensored.md).
- **Fast unmapped recipe selected (2026-12-06).** The public catalog entry now
  points at `...-cache-v1.json` (`--load-mode none`). It loaded in 24.95 s at
  20.04 GiB free and answered through OpenCode and the controller: 60.7 tok/s on a
  41-token reply, 57.1 on a 1,082-token reply, versus 48.1 mapped. It does not
  reproduce 73.5; the driver changed after that number and the bundle differs.
  Automatic fallback and explicit paging of the copied weights ARE implemented
  in source and tested, but INACTIVE: no catalog entry declares them and the
  deployed controller's 27 modules do not include
  `interactive_load_fallback.py`. The public fast identity can now DECLARE the
  ready-only working-set control (`windows-pageable-working-set-ready-only-v1`)
  while the retained profile stays byte-identical and declares nothing; no
  startup cap is possible for the copied path.
  Record: [2026-12-06 fast recipe](2026-12-06-fast-recipe-selected.md).
- Sustained 70-75 tok/s is **not met** (2026-12-06 00:58). The first predeclared
  position hit the 8,192-token cap with no code and measured 48.103 tok/s decode /
  258.199 tok/s prefill; P2-P4 and the 12K request were not sent. The 2026-11-14
  screen on the adaptive mapped identity (different pin, cold-boundary adapter)
  measured 43.02/48.22 and 237.3/260.7. The 73.57 figure belongs to the unmapped
  `cpu16-u256-mtp3-t10-cache-v1` recipe; 74.03 to the never-installed 2026-11-08
  CPU-vision/u512 host screen.
  Record: [2026-12-06 sustained attempt](2026-12-06-sustained-70tps-attempt.md).
- **Physical-RAM pacing gate qualified offline, decided not to deploy
  (2026-12-06).** The bounded CPU/source proof passes (17/17, three consecutive
  runs), but the acceptance criterion "one declared live load under measured
  pressure" was NOT exercised: it needs authority for a gate-enabled load under
  controlled pressure. The gate stays default-off; saved guards and the
  installed admission-only bundle are unchanged.
  Record: [2026-12-06 physical-RAM pacing gate](2026-12-06-physical-ram-pacing-gate.md).
- **Controller is down (2026-12-06).** Controller PID 9704 exited and left a
  stale `D:\Codex\strata\runtime\owner.json` naming it (written 09:25). Nothing
  listens on 8082, 8083, 19082 or 19083. Do not start it without authority.
- **Combined-tree verification (2026-12-06).** `python -B
  scripts/checks/check_repository.py` exit 0: 300 Python files, 20 skills, 23
  PowerShell scripts, no failures. Full suite exit 0: `Ran 693 tests`,
  `OK (skipped=33)`. Both ran on the combined tree on the first attempt with no
  retry.
- Record: [2026-12-05 CyberTiel native allocation on D:](2026-12-05-cybertiel-native-allocation-d.md).

## Benchmark evidence

Benchmark reports are preserved in [the results index](../benchmarks/results/README.md).
The latest complete matched host result is
[74.03 TPS with real vision](../benchmarks/results/2026-11-08_cybertiel-70tps-cpuvision-win.md)
(host benchmark only; it failed native multi-turn VRAM admission). Configured
131072 context is not proof of occupied-context or broad vision quality. The
[protocol](../benchmarks/protocol.md) governs future comparisons.

## Open gates

- Matched decode/prefill improvement under the current runtime.
- The adaptive mapped profile's throughput cost is not attributed: 43.0-48.2 tok/s
  across two profile pins and two native bundles, versus 73.57 on the unmapped
  `cpu16-u256-mtp3-t10-cache-v1` recipe. The engine warns that CPU tensor overrides
  with `mmap` cost performance, and 1.48M decode page faults were measured on
  2026-11-14. Board `mxbfrpz9-u-fqfl57`.
- Adaptive residency gaps: the default-off physical-RAM pacing gate is not
  deployed, VRAM recovery is unverified, and a bound+recovery cycle has not been
  exercised repeatedly. Epic `mxbfrcql-4-bp6yfh`.
- The rebuilt admission-only bundle produced one observation (48.103 decode /
  258.199 prefill, capped, no natural stop); it has no matched control and is not
  speed-qualified.
- The cold-boundary MTP prefill fix has its source revision identified and its
  candidate rebuilt offline, but the candidate is unqualified and uninstalled;
  live qualification of it needs its own authority.
- Paused benchmark profiles still pin H: manifests and are unloadable until
  migrated.
- Occupied near-128K and broad image quality remain unclaimed.
- Physical VRAM-page migration is not qualified.

## Known pre-existing skips (not caused by 2026-12-06)

The historical domain-v2 tests in `test_cybertiel_ubatch_screen` now skip
(`test_cybertiel_ubatch_screen.py:114-121`): the 2026-11-08 predeclared plan pins
model paths under `F:\models\...` while the live profile uses
`F:\Strata-data\models\...` after the model-library move. The predeclaration is
benchmark evidence from 2026-11-08 and is not edited to match. This is consistent
with the current suite result: 33 skipped, 0 errors.
`scripts/checks/check_repository.py` passes.

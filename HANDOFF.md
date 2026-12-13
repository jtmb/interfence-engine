# Current handoff  -  interfence-engine (standalone)

Updated 2026-12-12 for the Qwen4-35B-A3B hybrid MoE (IHM) delivery; the
2026-12-10 NVIDIA Ornith delivery follows it. Older operational observations
below retain their original dates and are not live state. This repository is the standalone extraction of
`libs/interfence-engine` from the private `veyra-monorepo`
(commit `77dc53c86`, 2026-11-20). Provenance and byte-level inventory:
`docs/operations/2026-11-24-standalone-extraction.md`.

## Current delivery  -  2026-12-12: Qwen4-35B-A3B hybrid MoE (IHM, MOD-05)

The IHM epic qualified Qwen4-35B-A3B UD-IQ1_S (MOD-05, Unsloth revision
`3260a77d`) on this GTX 1660 Ti / 5900X / 16 GB host. Configuration: 131,072
context, thinking on, the first 28 expert layers on the host, q4_0 KV.

**This supersedes the 2026-12-10 "Qwen4 removed below 30 tok/s" rows below for
this route.** Those rows measured the official Strata Compact engine and the
Q4 PLE engine, which remain below threshold.

- **Engine.**
  - Native llama.cpp `b13171` build for sm_75, with the opt-in patch
    `scripts/runtime/patches/llamacpp-b13171-dio-map-host.patch`.
  - Variant pin `b13171-cuda12.4-sm75-maphost`, installed at
    `F:\Strata-data\install\llamacpp-b13171-cuda12.4-sm75-maphost`.
  - Host experts are file-mapped (reviewed adapter
    `llamacpp-dio-mapped-host-v1`). The owned working-set control adapts
    residency to free RAM, under the saved 2 GiB headroom and the 200 MB guards.
- **Model files.** Both shards live on the D: SSD at
  `D:\Interfence-data\models\unsloth-Qwen4-35B-A3B-GGUF-3260a77d\`. This is an
  owner exception to the F: library: when RAM is short, experts are re-read
  from the file. The catalog declares the location in
  `model_library_extra_roots`.
- **Controller and OpenCode.** Catalog entry `qwen4-35b-a3b-ud-iq1s-ihm-128k`,
  profile `qwen4-35b-a3b-ud-iq1s-ihm-128k-maphost.json`. OpenCode reaches it as
  provider model `interfence-engine/qwen4-35b-a3b-ud-iq1s-ihm-128k`.
- **Results**, from the AB/BA record at
  `docs/benchmarks/results/2026-12-12_ihm-qualification.md`:
  - Candidate positions decoded at **33.91 and 35.55 tok/s** pooled, all
    answers correct, no guard stop.
  - At 38.5K depth it decoded at 35.28 tok/s.
  - When RAM is tight it runs at 8-10 tok/s instead of stopping.
  - Upstream llama.cpp is guard-stopped on this host, so this is not an
    accepted speed change over a control.
  - About 120K filled context (2026-12-12, owner requirement): 120,358 tokens
    at 33.13 tok/s standalone, and 121,037 tokens at **31.32 tok/s through
    OpenCode**, with correct recall. RAM was freed by trimming other processes'
    working sets, closing nothing: 8.1-8.2 GiB were available at start, and
    the lowest during the OpenCode run was 1.9 GiB. A 120K prompt takes about 16 minutes to
    prefill.
  - For long prompts through OpenCode, the controller catalog sets
    `backend_read_timeout_seconds: 3600` and the OpenCode provider sets
    `headerTimeout: 3600000`.
  - Speculation and sparse attention were not built.
- **Commits.** Local `main` up to the IHM record commits; not pushed.

## Previous delivery  -  2026-12-10

The owner requested NVIDIA/CUDA support for his father's GTX 1660 Ti (6 GB),
Ryzen 5900X, 16 GB DDR4 and SATA machine. The offered model is **Ornith 1.0 9B
Q4_K_M at 131,072 tokens through the guarded llama.cpp CUDA route** (a thinking
model), one model loaded at a time. Granite 4.0 H Tiny was removed at the
owner's request because it has no thinking/reasoning channel; its measurements
stay in the qualification record as history. The owner removed Inkling 2 Mini
SQ-10 and Qwen4 Compact after they measured below the 30 tok/s threshold; their
measurements stay in the qualification record as history.

- [Implementation plan and pinned-source audit](https://github.com/jtmb/interfence-engine/blob/main/docs/planning/operations/2026-12-10-nvidia-1660ti-three-models.md)
- [Fresh-session handoff](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/HANDOFF.md)
- [Structured tracker](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/plan.json)
- [Planning validation](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/VALIDATION.md)

The audit baseline is `99973fbc315334df80bb4b4acc368c28ff29ef25`. CUDA compute
code was already vendored; the package selection, NVIDIA guard telemetry, exact
model/profile contract and launch integration are implemented (WP-01 to WP-08).
This work grants no new load, activation or promotion authority.

### Live target result (2026-12-10, this GTX 1660 Ti machine)

Owner viability threshold: **>=30 decode tok/s** at the fixed text-only 4K
profile. Measured with complete correct answers and clean retirement:

| Model | Decode tok/s | Outcome |
| --- | --- | --- |
| Ornith 1.0 9B Q4_K_M (llama.cpp b13146 CUDA 12.4 MMQ build, all layers on GPU, `--load-mode none`) | **42.8-44.7 at 4K; 33.57 at empty 131,072** | **offered model (thinking)** |
| Granite 4.0 H Tiny Q4_K_M (131,072 context, Q8 KV) | **72.34 at 124,061 filled tokens; 92.72 at 62,061** | removed by owner (no thinking) |
| Qwen4-35B-A3B Compact + Q4 PLE (official Strata, 131,072 ctx) | **2.1 decode / 2.2 prefill short** | removed by owner (not acceptable) |
| Inkling 2 Mini SQ-10 (removed by owner) | 12.9-14.9 | measured, below threshold |
| Qwen4 Compact + Q4 PLE (removed by owner) | 2.3-6.3; 4K prefill fails | measured, below threshold |

The full record, package pins and sweep evidence are in
[the qualification record](https://github.com/jtmb/interfence-engine/blob/main/docs/operations/2026-12-10-nvidia-1660ti-qualification.md).
Inkling pinned only 1.38 GiB of experts in VRAM; Qwen's 23 GiB active state
exceeds the 22 GiB of VRAM+RAM. Both would need more memory or a different engine
placement to approach 30 tok/s; Ornith already clears it.

WP-01 to WP-08 are implemented, independently reviewed and accepted. PR #1 is
merged as `01e604cd`; the implementation, registration and this record are
committed and pushed on `main` so a fresh clone contains the same source, tests
and evidence.

## Previous operational state — recorded 2026-12-06

- **Nothing is running: verified idle boundary (2026-12-06).** Controller PID
  9704 EXITED on 2026-12-06; nothing listens on 8082/8083/19082/19083 and no
  llama-server or strata process exists. `D:\Codex\strata\runtime\owner.json`
  still names PID 9704 and is a STALE record. The official Qwen4 stack is not
  loaded; an owned idle boundary is available.
- **Physical-RAM pacing gate  -  DONE, decided NOT deployed (2026-12-06).** Card
  `mxbfrpz1-6-7xn6p2` closed as "qualified offline, decided NOT to deploy, live
  criterion NOT exercised", independently approved. 12 synthetic + 5
  real-telemetry cases; the fixture extracts the gate verbatim from
  `native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp` and pins both
  the gate function and `host-commit-admission.hpp`; it asserts the gate call at
  line 164 precedes both `.allocateMemory(` calls at 218 and 235, so
  pre-allocation pacing is provable without a model load. A `test_*.py` wrapper
  now runs in the suite (before, `unittest discover` never executed it). Saved
  guards unchanged: all four 200,000,000, settings `9f5ab0cc…`, installed
  manifest `b8dc8bc3…`, projector `1985d878…`. Record
  `docs/operations/2026-12-06-physical-ram-pacing-gate.md`; memory note
  `docs/memory/physical-ram-pacing-gate-default-off.md`.
- **Pacing-fixture defect fixed (2026-12-06).** Its would-pace cases were
  NON-DETERMINISTIC: one stale available-RAM sample plus `available + 1 GiB`
  drifted and produced a false 17/17 that a re-run reduced to 15/17. The floor is
  now `ullTotalPhys + 1 GiB` with a 64-byte charge, unobtainable by construction
  because Windows derives available from the same physical page set as total;
  two consecutive runs are 17/17.
- **Idle preflight defect fixed (2026-12-06).**
  `scripts/checks/verify_host_ram_candidate.py` refused on the mere EXISTENCE of
  any `*-managed-admission.json` without reading it. New `live_admission()`
  decides liveness from `psutil.Process(pid).create_time()`, following the
  precedent at `guarded_qwen_backend.py:832-844`: a retired record with a dead
  PID no longer blocks, a live PID still blocks even if marked retired, a reused
  PID with a different creation time is not the same admission, and
  malformed/unreadable/oversized/reparse records still refuse. 5 focused tests,
  independently reviewed APPROVED, first-hand verified. Memory note
  `docs/memory/admission-marker-liveness.md`.
- **Host-RAM synthetic path QUALIFIED at verified idle (2026-12-06).** All four
  owner-authorised bounded positions PASS on a fresh receipt
  `host-ram-candidate-f3af25cd…-retry-c9b3dc86edfa.jsonl`: `default`,
  `ram-enabled`, `ram-refuse` (real RAM refusal), `commit-refuse` (real commit
  refusal), `model_loaded: false` in every position, final
  `{"positions": 4, "state": "passed_synthetic_only"}`. An earlier attempt burned
  one receipt on `0xC0000135 STATUS_DLL_NOT_FOUND` because `libomp.dll` was
  missing; it never reached the GPU. `libomp.dll` is now staged
  (`verify_host_ram_candidate.py:488`). Spent receipts preserved, never replayed.
  **Still unrun:** the matched 8K B/A/A/B comparison (`mxbfry12-18-oyjyur`),
  which needs an authorised model load AND a qualified host-RAM candidate bundle
  that does not exist (its profile points at an H: manifest that is gone).
- **Cold-boundary shader card  -  RECOVERED but OPEN (2026-12-06).** Source
  `abb76ab380c7f3f731e365a859fb4cc64e939bb8` (b11988), compiler SDK 1.4.357.0,
  offline candidate 11 files / 69,514,752 bytes / manifest `f3af25cd…`, status
  `UNQUALIFIED_NOT_INSTALLED`. The installed admission-only bundle re-verified
  11/11 with fresh hashes, manifest still `b8dc8bc3…`. The verifier now compares
  all 1,575 named shader outputs (1,341 match once, 234 twice per DLL) instead of
  32, is path-portable via `STRATA_ROOT`, and disassembly shows the cold-boundary
  reset IS PRESENT in the candidate `llama-common.dll`  -  presence, not
  execution. The card is OPEN: it cannot close on "cannot be recovered" because
  it WAS recovered; the only route left is owner authority to install and
  qualify unqualified native bytes at an idle boundary. Record
  `docs/operations/2026-12-06-cybertiel-shader-provenance.md`; memory note
  `docs/memory/cold-boundary-candidate-stays-offline.md`.
- **Fast recipe is the active catalog entry (2026-12-06).** The public entry
  points at `...-cache-v1.json` (`--load-mode none`), not the adaptive mapped
  profile; it loaded in 24.95 s at 20.04 GiB free and answered at 60.7 tok/s
  (41-token reply) and 57.1 (1,082-token) versus 48.1 mapped, not reproducing
  73.5 (driver and bundle changed; attribution open). Automatic fallback and the
  ready-only paged offload are IMPLEMENTED AND TESTED BUT INACTIVE: no catalog
  entry declares them, no measured cutoffs exist, and the deployed controller
  (27 modules) lacks `interactive_load_fallback.py`. The public fast identity can
  now DECLARE the ready-only working-set control while the retained profile
  stays byte-identical and declares nothing; no startup cap is possible for the
  copied path. Deploy snapshot `status: match`, 89 files, `problems: []`.
  Record:
  [2026-12-06 fast recipe](docs/operations/2026-12-06-fast-recipe-selected.md).
- **Residency cost observed (2026-12-06).** The controller pays a ~16 GiB
  CyberTiel load per chat turn because the OpenCode `strata` provider unloads
  after each response. There is NO auto-load logic in the controller; all four
  observed sessions were client-initiated and ended by explicit `/v1/unload`
  (`status: bounded_inference_completed`, `retired: true`). Candidate fix
  recorded, not implemented: keep the model resident and let the 3,600 s idle
  timeout retire it.
- **`/health` nuance (2026-12-06).** During `switching` it reports `loaded:true`
  with no engine process; during `loading` it reports `loaded:false` while the
  engine starts. `transition` is the honest signal; the public projection omits
  it.
- **Final combined tree verified, first attempt, no retry (2026-12-06).**
  `python -B scripts/checks/check_repository.py` exit 0 (300 Python files, 20
  skills, 23 PowerShell, no failures); `python -B -m unittest discover -s
  scripts/checks -p 'test_*.py'` exit 0, `Ran 695 tests`, `OK (skipped=33)`;
  `snapshot_deployment.py --json` exit 0, `status: match`, 89 files.
- **CyberTiel live control, and a same-engine second request (2026-12-06).** At
  a verified idle (21.3 GiB free) CyberTiel loaded twice on the fast unmapped
  profile (pin `cf01631f…`, `--load-mode none`, 16 CPU blocks). The frozen 8K
  request measured **67.205 tok/s** decode / **544.6** prefill (1.40x/2.11x the
  mapped 48.103/258.199) but hit the 8,192 `length` cap with 28,813 reasoning
  characters and no code - the same reasoning length as the mapped run, so the
  cap is not a load-mode effect; both 8K positions are invalid benchmark
  positions and the ratio is a timing pair. A second fresh load sent 8K then 12K
  on one engine: 12K **stopped naturally with oracle-passing code**, 69.441
  tok/s decode, 531.2 prefill, exit 0 over 600 randomized cases and three
  context keys recalled in order (it ignored the no-markdown and three-constant
  instructions, recorded). Both bodies disable prompt caching, so the zero
  reused prefix is forced. Guards, protected files and retirement were verified
  unchanged. The preserved `qwen-managed-admission.json` was left untouched by
  owner decision; the four authorised synthetic GPU positions stay unrun and
  unexempted because a verified idle boundary and a quiet workstream were not
  both available, not because that record blocks the gate. Record:
  [2026-12-06 CyberTiel frozen 8K live control](docs/operations/2026-12-06-cybertiel-frozen-8k-live-control.md).
- **Models (2026-12-05/06).** Retired: Qwopus3.8 27B Coder Flash and both Strata
  Coder IQ1_M entries (95.62 GB), the llama.cpp Qwen4 path (catalog 12 -> 11,
  33.12 GiB; `strata/qwen4` gone), and an abliterated Qwen4 at the owner's
  request. The official engine serves Qwen4 about 3x faster (`q4_lite 0.1.75.1`
  Compact on 8083: 145.6 tok/s short, 143.8 on 21,210 tokens;
  `strata-official/qwen4-official`). Uncensored Ornith Q8_0 (442 tensors,
  `blk.32` MTP, 122.31 tok/s) is `strata/ornith-uncensored`. F: 526.11 GiB free;
  receipts in `D:\Codex\strata\evidence`. Records:
  [Qwen4](docs/operations/2026-12-06-qwen4-install.md),
  [official](docs/operations/2026-12-06-qwen4-official-engine.md),
  [uncensored](docs/operations/2026-12-06-qwen4-uncensored.md),
  [Ornith](docs/operations/2026-12-06-ornith-uncensored.md).
- **App (2026-12-06).** Renamed **Interfence Engine**; `./build.ps1` packages
  `scripts\runtime\strata-latest.ps1` and finds a minimal Rust install (exe
  sha256 `85AD8F79…D64D9`). `src/official.rs` adds the 8083 endpoint
  (inventory, loaded state, hidden start, stop); 5 rows,
  `qwen4-35b-a3b-compact` Loaded from the engine; load/unload coordinate the
  stacks (CyberTiel 23.8 s; stop released 15 GiB). Built `F50E5D4E…`. Record:
  [app official endpoint](docs/operations/2026-12-06-app-official-endpoint.md).
- OpenCode (v2.4.3) lists `strata` with `cybertiel`, `ornith` and
  `ornith-uncensored` (credential: stored `strata` integration; block in
  `~/.config/opencode/opencode.jsonc`); `strata/qwen4` was removed and
  `strata-official/qwen4-official` remains.
- **Sustained 70-75 tok/s is not met (2026-12-06).** The first predeclared
  position sent the frozen 8K only, hit the cap with no code and measured
  **48.103 tok/s** decode / **258.199** prefill; P2-P4 and 12K were not sent. The
  2026-11-14 mapped screen measured 43.02/48.22; 73.57 belongs to the unmapped
  `cpu16-u256-mtp3-t10-cache-v1` recipe and 74.03 to a never-installed host
  screen. Record:
  [2026-12-06 sustained attempt](docs/operations/2026-12-06-sustained-70tps-attempt.md).
- Full record: [2026-12-05 CyberTiel native allocation on D:](docs/operations/2026-12-05-cybertiel-native-allocation-d.md).
- `app/` holds the rebuilt Rust/egui app; `./build.ps1` rebuilds and repackages;
  Cargo output stays in a temp target directory. Disposable output goes to
  `artifacts/` (`scripts/runtime/artifact_root.py`, override
  `INTERFENCE_ARTIFACT_ROOT`).

## Previous operational workstream — objective and next action

- **December 6 board checkpoint:** the read-only deployment inventory, frozen
  test errors, fixed GPU-placement limit, unexercised pressure observation,
  speed attribution limit, Memory guards display and owner-approved source-only
  commits have independent approval. The cold-boundary candidate is recovered
  and validated offline (`UNQUALIFIED_NOT_INSTALLED`), not installed; the
  earlier proposal to close that card on the documented decision branch is
  WITHDRAWN after independent review. Pre-launch fallback and the copied-page
  control are implemented and tested but inactive; no production cutoff is
  qualified. See [shader provenance](docs/operations/2026-12-06-cybertiel-shader-provenance.md)
  and the [host-RAM comparison](docs/operations/2026-12-06-cybertiel-host-ram-comparison.md).
- **Active objective:** make the selected CyberTiel model load, answer and
  adapt/recover RAM and VRAM with the owner's normal applications left running,
  then improve decode first and prefill second without reducing quality or
  weakening guards. The remaining adaptive-residency follow-ups (VRAM recovery,
  one declared pressure cycle) hang off epic `mxbfrcql-4-bp6yfh`.
- **Next action:** the only outstanding owner decision is authority for (a) an
  authorised CyberTiel model load at a verified idle boundary for the matched
  host-RAM comparison  -  which additionally needs a qualified host-RAM candidate
  bundle that does not exist  -  and (b) installing the offline cold-boundary
  candidate for live 8K->12K qualification. Neither is inferred. Benchmarks
  stay paused; do not start the controller.
- **Before any load:** check an owned idle boundary (no other Strata engine, no
  controller on 8082/19082) and a fresh DXGI LUID for benchmarks; an idle
  boundary is verified now.

The installed runtime remains at `D:\Codex\strata`, models at
`F:\Strata-data\models`, and the shared controller on 8082 with one private
backend on 19082 when it runs. Backend IDs and `STRATA_*` names are compatibility
identities. The interactive CyberTiel path reads no `H:`. Paused benchmark
profiles under `deploy/profiles/` still pin `H:` manifests and are not loadable
until migrated; `H:` otherwise survives only in dated evidence and frozen
snapshots.

## Paused / do not resume unchanged

Benchmarks are paused. Earlier speed schedules remain stopped. Protected targets
are listed in `AGENTS.md`; never retry a refused delete or move through another
path.


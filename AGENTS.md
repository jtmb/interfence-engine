# Working on interfence-engine

This repository is the standalone home of the engine component. It was extracted
from the private Veyra monorepo (`libs/interfence-engine`) on 2026-11-24; see
[docs/operations/2026-11-24-standalone-extraction.md](docs/operations/2026-11-24-standalone-extraction.md)
for the exact source revision, file inventory and binary hashes.

**Owner communication:** every user-facing link must be an absolute `https://`
URL. Never emit relative paths, `file://`, drive paths or `http://` links; for
local-only artifacts, quote the absolute path and inline the content instead.

## Where things are

- Source of truth: this repository. The monorepo copy remains the historical
  upstream of the extraction; do not recreate the retired standalone originals.
- Current goal, latest results and next action: root `HANDOFF.md`; status
  `docs/operations/status.md`; live CyberTiel record
  `docs/operations/2026-11-14-adaptive-ram-live.md`.
- Full dated checkpoint log (2026-11-01 to 2026-11-15) lives verbatim at
  `docs/history/history-2026-11-15-agents-checkpoint-log.md`. It is evidence, not
  current instruction; read it only when a specific earlier result matters.
- Layout: `scripts/runtime/` service/backends/controls **and the native app source
  at `scripts/runtime/interfence-engine/`**; `scripts/benchmarks/` runners and
  frozen verifiers; `scripts/checks/` CPU-only checks; `scripts/history/` preserved
  non-runnable source; `native/` vendored llama.cpp snapshot; `deploy/` hash-pinned
  runtime snapshot and restore tooling; `docs/` guides, benchmark reports and
  provenance; `.agents/skills/` (see `SKILL-INDEX.md`).
- Built Windows application: `app/` (`interfence-engine.exe`, icon, assets,
  guarded control helpers). Rebuild and repackage with `./build.ps1`.
- Hey Dummy plugin/provider source belongs to the separate `hey-dummy` project;
  never copy it here.

## Storage

New disposable output goes under `artifacts/` at the repository root. Resolve it
with `scripts/runtime/artifact_root.py` (`owned_root()`, `ensure_owned_root()`,
`require_owned()`); set `INTERFENCE_ARTIFACT_ROOT` to relocate it for a one-off
run or a test sandbox. Never add a drive-letter or WSL-mount artifact root.

The installed runtime and existing private state stay at `D:\Codex\strata`; model
weights stay in the owned library `F:\Strata-data\models`. LM Studio's `F:\models`
and settings are never used or modified by our loader. Windows install paths,
backend IDs and protocol/env names (`STRATA_*`) are compatibility identities: do
not rename them. `H:` and `/mnt/h/...` paths inside `docs/history/`, dated
`docs/operations/` records and the frozen `deploy/` manifests are historical
evidence and are never read at runtime.

## Standing owner decisions

- **Modular by default:** discover models/capabilities; no model-name, family,
  size or inventory-count branches in generic UI, benchmarks or history.
- **Workloads stay running:** never close or pause user apps to win a result.
  ChatGPT being open is not an acceptance requirement (2026-11-15). The
  2026-11-09 "GPU-side only, no CPU placement/thread tuning" rule was given for
  Ornith 9B; CyberTiel expert placement (CPU16/17/26) has owner-approved history.
- **Interactive guards** are the saved Memory guards settings (default 200 MB
  RAM and commit admission/stop). Benchmark guards are separate and stricter.
  Never weaken a guard to obtain a result.
- **CyberTiel invariants:** UD-Q4_K_XL, every expert, integrated MTP, context
  131072, Q8 target/draft KV, thinking on, 8192-token cap and existing
  placement/sampling. Priority: decode TPS first, prefill second.
- One shared controller on port 8082 owns one private backend on 19082. Never
  launch a second model server or bypass its queue, ownership or retirement.
- Monitoring GETs never load a model or extend idle time.
- **NVIDIA/CUDA support is additive (2026-12-10):** never override, retune or
  reinterpret the Vulkan/AMD configurables, build selection, profiles or
  optimizations that make the AMD cards work. NVIDIA gets its own backend
  variants, telemetry adapter and profiles alongside them; existing engine IDs,
  defaults and pinned AMD settings stay byte-identical.

## Benchmark acceptance

Every accepted speed change needs matched, comparable evidence (fresh AB/BA or
the declared protocol in `docs/benchmarks/protocol.md`) and a tradeoff report.
Never accept a peak repeat, partial/truncated answer, failed oracle, reduced
context or reasoning-only output. Report load, TTFT, tokens, every position,
pooled decode/prefill, memory, correctness and retirement. Preserve failures; do
not replay a spent failure unchanged or rerun a passing comparison for
reassurance. No automatic promotion. Name runs
`YYYY-MM-DD_HHMMSS_descriptive-name` (America/Toronto); raw results stay private,
only sanitized reports go under `docs/benchmarks/results/`.

## Checks

`scripts/checks/check_repository.py` and the CPU unit tests run with the installed
Python and bytecode disabled. Resolve the interpreter as `python`, then `py` on
Windows and `python3` elsewhere; the pinned runtime interpreter at
`D:\Codex\strata\candidate-0.1.52\control\python\python.exe` is an acceptable
explicit alternative when the platform interpreter is missing a dependency.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& python -B scripts/checks/check_repository.py
& python -B -m unittest discover -s scripts/checks -p 'test_*.py'
```

Ordinary checks never load a model, initialize a GPU, download weights or restart
services. GitHub Actions stays off. Model loads, service restarts, activation and
promotion need their own authority and an owned idle boundary.

## Cleanup and protected targets

Remove only proven regenerable inactive output after verifying ownership,
containment and no active references; record exact paths/bytes. A failed safety
check or policy refusal protects that exact target: never retry it through
another path or tool. Protected:

- `F:\Lean-AMD\strata` and its historical evidence.
- `F:\models\mradermacher\Ornith-1.5-35B-A3B-MTP-i1-GGUF\Ornith-1.5-35B-A3B-MTP.i1-Q4_K_M.gguf.partial`.
- `D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\opencode-registration-smoke`
  and `...\qwopus-opencode-smoke`.
- The seven fixture `tmp` targets under
  `D:\Codex\strata\model-setup\2026-11-09-agentic9b\` (see
  `final-scratch-reconciliation.json`).
- The 77 H-side inputs (86,810,548 B) that failed exact regeneration (HANDOFF).
- The SHA-pinned original `mtmd.dll` (`1985d878...`): a required runtime
  dependency, never a cleanup target.

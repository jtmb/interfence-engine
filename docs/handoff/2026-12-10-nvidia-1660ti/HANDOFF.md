# Fresh-session handoff: GTX 1660 Ti and the selected model

Date: 2026-12-10 (America/Toronto)

Status: **delivered and qualified at 131,072 tokens. The offered model is Ornith
1.0 9B Q4_K_M (thinking model; 42.8-44.7 tok/s at 4K, 33.57 at empty 131,072).
Granite 4.0 H Tiny was removed at the owner's request because it has no
thinking/reasoning channel; Inkling 2 Mini SQ-10 and Qwen4 Compact were removed
from the deliverable at the owner's request after measurement.**

Reviewed base: `99973fbc315334df80bb4b4acc368c28ff29ef25` on `main`. Delivery:
commit `2d44905` (implementation, tests, qualification record) plus `0b94ab5`
(handoff correction), both on `origin/main`.

## Read first

- [Repository instructions](https://github.com/jtmb/interfence-engine/blob/main/AGENTS.md).
- [Qualification record](https://github.com/jtmb/interfence-engine/blob/main/docs/operations/2026-12-10-nvidia-1660ti-qualification.md) - live measurements, memory, retirement and the removed-model history.
- [Plan, evidence and acceptance criteria](https://github.com/jtmb/interfence-engine/blob/main/docs/planning/operations/2026-12-10-nvidia-1660ti-three-models.md).
- [Structured tracker](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/plan.json) and [validation record](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/VALIDATION.md).

## Target and the delivered selection

The target is the owner's father's **GTX 1660 Ti with 6 GB VRAM, Ryzen 5900X,
16 GB DDR4 and SATA storage without NVMe**. Observed there: Windows 11 Pro build
10.0.26300, driver 610.88 / CUDA UMD 13.3, SATA SSD.

| ID | Exact model artifact and upstream repository | Route | Result |
| --- | --- | --- | --- |
| MOD-03 | `ornith-ai/Ornith-1.0-9B-GGUF`: `ornith-1.0-9b-Q4_K_M.gguf` (5,629,108,704 bytes, revision `3296bc7a...`) | Guarded llama.cpp b13146 CUDA 12.4, all layers on GPU, `--load-mode none`, 131,072 context | **offered (thinking); 42.8-44.7 tok/s at 4K, 33.57 at empty 131,072** |
| MOD-04 | `ibm-granite/granite-4.0-h-tiny-GGUF`: `granite-4.0-h-tiny-Q4_K_M.gguf` (4,230,976,352 bytes, revision `240a43d5...`) | Historical (removed from the offered catalog by the owner: no thinking channel) | 72.34 tok/s at 124,061 filled tokens (history) |

MOD-01 (Qwen4 Compact + Q4 PLE) and MOD-02 (Inkling 2 Mini SQ-10) are **not
offered**: they measured 2.3-6.3 and 12.9-14.9 tok/s on this machine and were
removed by the owner on 2026-12-10. Their measured ceilings and limiting factors
stay in the qualification record as history. The downloaded files were not
deleted; removing library files needs its own instruction.

Qualification is **text only, 131,072 total context tokens and one model/request
at a time**. The Ornith profile keeps the existing catalog's Ornith 1.5 Q8
profile untouched; Granite and Ornith are distinct models.

## What was implemented

| ID | Scope | Evidence |
| --- | --- | --- |
| WP-01 | Typed installation/GPU records and a pure compatibility resolver, with AMD, GTX 1660 Ti, Tensor-Core NVIDIA and unknown-device fixtures | `scripts/runtime/hardware_capabilities.py`, `scripts/checks/test_hardware_capabilities.py` |
| WP-02 | Identity-checked NVIDIA telemetry (exact bus/device/function + LUID) feeding the existing guard Policy; missing/stale/wrong-device data refuses | `scripts/runtime/device_telemetry.py`, `scripts/runtime/nvidia_windows.py`, `scripts/checks/test_device_telemetry.py` |
| WP-03 | Explicit CUDA variant manifests with pinned hashes/sizes/toolchain and side-by-side rollback; Vulkan/HIP defaults unchanged | `scripts/runtime/backend_updates.py`, `scripts/checks/test_backend_variants.py` |
| WP-04 | Exact Ornith/Granite declarations (immutable revision, bytes, SHA-256) and bounded text-only CUDA profiles; tampering refuses | `scripts/runtime/nvidia_models.py`, `scripts/checks/test_nvidia_models.py` |
| WP-05 | Declared official engine component and exact launcher binding, preserved alongside the owned 8082/19082 controller | `scripts/runtime/interfence-engine/src/official.rs` |
| WP-06 | Offline checks, package reconciliation and a rebuilt release app | `artifacts/nvidia-1660ti/check_repository.log`, `app/interfence-engine.exe` |
| WP-07 | Live qualification of the selected model with complete answers, memory, commit and proven retirement | the qualification record |
| WP-08 | Placement sweep retained all-GPU offload; deferred comparisons recorded | `artifacts/nvidia-1660ti/ornith-sweep-ngl.jsonl` |

## Registered routes (2026-12-10)

- **Runtime root:** `D:\Codex\strata` now holds a minimal `models.json` with the
  single offered exact profile, Ornith 1.0 9B at 131,072 tokens. Weights stay
  in `F:\Strata-data\models`. The Granite profile/weights were deleted at the
  owner's request on 2026-12-11; the Ornith-4K profile remains on disk as history
  but are no longer listed.
- **Guarded controller:** port 8082 / private backend 19082 with identity-checked
  NVIDIA telemetry. Measured through it: Ornith complete `391` with 642 reasoning
  characters after restoration; earlier 131072 controller answer 33.57 tok/s.
- **OpenCode Desktop:** provider `interfence-engine` at `http://127.0.0.1:8082/v1`; the
  offered model is `interfence-engine/ornith-1.0-9b-q4-k-m-cuda-128k`. The controller
  auto-loads on first request and unloads after 300 s idle by default (user-settable
  via `POST /v1/idle`). Qwen4 is available separately as provider
  `interfence-engine-qwen` on :8083 — start the official engine first (app official
  start or the candidate-0.1.77 launcher); it measured 2.1 tok/s here.
- **Interfence Engine:** the rebuilt app lists the Ornith entry from the catalog. `STRATA_CONTROLLER_ORIGIN` and `STRATA_API_KEY` override the fixed
  LAN origin and DPAPI key without changing the defaults; only loopback or the
  fixed host is accepted.
- **Guard setting:** the owner-configurable dedicated VRAM reserve is 512 MiB on
  this 6 GB card; RAM/commit thresholds and all other guards are unchanged.

## Invariants and ownership

Keep the shared controller on **8082**, its single private backend on **19082**,
and the official adapter on **8083**, with mutual exclusion and positive
peer-state checks. These routes do not permit overlapping model residency.
Unknown, occupied or live peer states refuse conflicting actions.

`OfficialOwnerControl.stop()` still has no pinned authorized stop route and
refuses. **Automatic peer stopping is not implemented.** Preserve that refusal;
do not invent a stop command or kill another process. Queue managed
loads/switches/activation and prove process identity plus full retirement. A
closed port alone is insufficient. Monitoring GETs must never load a model or
extend idle time.

Preserve existing AMD/Vulkan behavior and all CyberTiel invariants, including
its 131072 context and fixed settings. Keep the saved **200,000,000-byte**
interactive RAM/commit thresholds unchanged and benchmark policy distinct.
Required telemetry stays finite, complete, fresh and device-matched;
unavailable measurements refuse. Normal user applications remain running during
trials. NVIDIA support is additive: no Vulkan/AMD configurable, profile or
threshold was changed.

## Verification performed

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B scripts/checks/check_repository.py                  # failures: []
python -B -m unittest discover -s scripts/checks -p 'test_*.py'
cargo test --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml
```

Focused suites: 64 tests OK (hardware capabilities 20, device telemetry 15,
backend variants 11, NVIDIA models 18).
`cargo test --locked official`: 23 passed before the removal, 22 after the
Inkling launch test was deleted with the model. The package was rebuilt from
source with `./build.ps1`.

Ordinary checks remain CPU-only. GPU/model trials require separate authority and
an owned idle boundary; GitHub Actions stays off. World-facing links in the
repository use `https://`; the local artifacts are referenced by path.

## Open items

- CUDA vs Vulkan and an MMQ build for GTX 16 were not run (no CUDA toolkit or
  compiler installed); the stock CUDA route already clears 30 tok/s.
- Optimal or required cold start, and the family's acceptable latency, are the
  owner's call; the offered Ornith thinking result is warm 33.57 tok/s at empty
  131,072 (slower filled), and Granite's no-thinking 72.34 tok/s at 124,061
  filled tokens is preserved as history.

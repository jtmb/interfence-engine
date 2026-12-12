# IHM qualification: Qwen4-35B-A3B UD-IQ1_S at 131,072 context on the 16 GB host

## Predeclaration (committed before any qualification position ran)

### What is compared

| Item | Value |
|---|---|
| Candidate (B) | IHM native build `b13171-cuda12.4-sm75` (`e88a53c7...`): upstream `88405c1a`, native sm_75 SASS, `GGML_CUDA_FORCE_MMQ=ON`, opt-in lazy-release patch inactive. |
| Control (A) | Upstream llama.cpp `b13171` Windows CUDA 12.4 release (`eeb76673...`), sm_75 as PTX only. |
| Model | MOD-05: UD-IQ1_S, revision `3260a77d`. The primary shard is in the F: library; the PLE shard is on the D: SSD via `--shard`. |
| Profile | The canonical MOD-05 arguments from `nvidia_models.profile_document('MOD-05', cpu_threads=12, context_tokens=131072)`: `--ctx-size 131072 --parallel 1 --device CUDA0 -ngl 99 --threads 12 --threads-batch 12 --n-cpu-moe 28 --load-mode dio --no-host --fit off --flash-attn on --batch-size 512 --ubatch-size 128 --cache-type-k q4_0 --cache-type-v q4_0`. |
| Runner | [`ihm_abba.py`](../../../scripts/benchmarks/ihm_abba.py), which runs [`ihm_screen.py`](../../../scripts/benchmarks/ihm_screen.py) per position: isolated port 18082, 200 MiB RAM floor, saved commit stop, controller-backend stop, quiet-window admission at 6,500 MiB available. |
| Order | A, B, B, A. That is two fresh matched pairs, AB then BA, each position a fresh load. |
| Requests per position | 3 repeats of arithmetic (`391`), `is_prime` code, and a recall haystack of about 4.9K tokens with the needle at 70% depth. Temperature 0, top-k 1, seed 42, thinking on, reasoning budget 1536. |
| Environment | Identical for both arms. `CUDA_CACHE_MAXSIZE=4294967296` so the control's JIT results persist. `LLAMA_LAZY_RELEASE` unset. |
| Control warm-up | One control warm-up run with the same profile, excluded from the comparison, fills the driver JIT cache before position 1. Without it the control's first batched prefill JIT-compiles for minutes (screening `110228`). |

### Decision rule

- **Candidate qualifies at the 30 tok/s target (4.9K depth tier)** when all of
  these hold:
  - Every candidate answer is correct with a natural stop.
  - No candidate position is guard-stopped or refused.
  - Pooled decode (generated tokens over engine decode seconds) is at least
    30 tok/s in each candidate position.
- **Candidate is an accepted speed change over the control** only with at
  least 5% pooled and paired-geometric decode improvement across the complete
  matched set, with no stopped position in either arm.
- **Failures:** every position and every failure is reported. A guard-stopped
  position is not retried silently. Any retry is a new, reported attempt.

### Depth tiers reported separately

These are not part of this AB/BA. They come from screening, at 131,072
configured context (see the
[screening record](2026-12-12_ihm-phase2-qwen4-iq1s-screen.md)).

| Depth | Screening result |
|---|---|
| 19,304 tokens | 32.44 tok/s, correct (`115656`) |
| 31,938 tokens | 31.55 tok/s, correct (`121122`) |
| 64K and near 128K | Not demonstrated. Every attempt was stopped at the 200 MiB floor by external allocation spikes from concurrent workloads on this 16 GB host. Reported as a no-go for this host under its normal workload. |

### Controller integration evidence (separate from the AB/BA)

MOD-05 is loaded through the shared controller (8082, backend 19082) with the
catalog entry `qwen4-35b-a3b-ud-iq1s-ihm-128k`. It must answer correctly
through the controller and through OpenCode's `interfence-engine` provider,
then unload and retire.

## Amendment 1 (2026-12-12, committed before any qualification position ran)

Owner decisions on 2026-12-12 changed what ships, so the candidate changes
before the first position runs. The original predeclaration above stays as
written.

- **No quiet-window wait.** The owner rejected waiting for free RAM. Each
  position is admitted immediately with at least 2,048 MiB available, the saved
  physical-residency headroom target. The 200 MiB floor and the saved commit
  stop are unchanged. Available RAM at admission is reported for every
  position.
- **Candidate (B):** the shipped MOD-05 configuration. This is build
  `b13171-cuda12.4-sm75-maphost` (`llama-server.exe` `e88a53c7...`, `llama.dll`
  `7999b8a8...`) with the reviewed adapter `llamacpp-dio-mapped-host-v1`
  environment (`LLAMA_DIO_MAP_HOST=1`, `GGML_CUDA_REGISTER_HOST=0`). Host expert
  weights are file-mapped, and the saved-policy owned working-set control is
  attached (`--residency`).
- **Control (A):** the upstream `b13171` CUDA 12.4 release (`llama-server.exe`
  `8f3d4c00...`). It uses the identical environment, arguments and residency
  control. Upstream does not read `LLAMA_DIO_MAP_HOST`, so its host experts
  stay private copies.
- **Model files:** both shards are on the D: SSD at
  `D:\Interfence-data\models\unsloth-Qwen4-35B-A3B-GGUF-3260a77d\`, under the
  owner's exception. `--shard` is no longer needed because the shards are
  co-located.
- **Profile:** the canonical MOD-05 arguments now include `--no-op-offload`.
  Both arms run with it.
- **Decision rule unchanged.** It applies to "when RAM allows", as the owner
  defined it: qualification needs every candidate position at ≥30 tok/s,
  correct, and not stopped. A candidate position below 30 tok/s because RAM
  fell short of full residency does not qualify, and is reported with its
  available RAM.

## Results

Pending.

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

## Results (2026-12-12, run under Amendment 1)

Raw per-position results are in `artifacts/ihm-phase2/<run_id>/result.json`.
The driver log is `artifacts/ihm-phase2/2026-12-12_qualification-abba.log`.

| Pos | Arm | Run | Admitted with | Load | Answers | Pooled decode | Lowest available | Outcome |
|---|---|---|---|---|---|---|---|---|
| warm-up | A | `185006` | 6,105 MiB | 29.3 s | 1 of 1 correct | 20.6 tok/s | 151 MiB | Excluded by design. Then stopped at the 200 MiB floor. |
| 1 | A | `185050` | 6,967 MiB | 25.5 s | 1 of 1 correct | 21.01 tok/s | 154 MiB | **Stopped** at the RAM floor at 47.4 s. Server private memory was 12,008 MiB. |
| 2 | B | `185142` | 2,376 MiB | 14.1 s | 9 of 9 correct, natural stop | **33.91 tok/s** | 1,915 MiB | Completed. |
| 3 | B | `185453` | 7,073 MiB | 9.6 s | 9 of 9 correct, natural stop | **35.55 tok/s** | 1,664 MiB | Completed. |
| 4 | A | `185800` | 6,774 MiB | 26.4 s | 1 of 1 correct | 17.72 tok/s | 47 MiB | **Stopped** at the RAM floor at 49.4 s. Server private memory was 12,005 MiB. |

### Per-request decode, candidate positions (tok/s)

Requests are labelled `a` (arithmetic), `c` (code) and `r` (recall), followed
by the repeat number.

| Pos | a0 | c0 | r0 | a1 | c1 | r1 | a2 | c2 | r2 |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 13.9 | 28.7 | 36.7 | 39.3 | 37.2 | 37.7 | 38.9 | 38.7 | 37.3 |
| 3 | 37.5 | 37.5 | 37.1 | 36.7 | 35.1 | 33.5 | 34.0 | 33.5 | 35.8 |

- **Recall prefill (4,869 prompt tokens):** 125.0 / 136.6 / 136.4 tok/s in
  position 2, and 124.5 / 126.7 / 121.3 tok/s in position 3.
- **Position 2 started cold.** It was admitted with only 2.4 GiB available, while
  the previous control's memory was still being released, and its first request
  paged host experts in from the SSD (13.9 tok/s). The pooled figure includes
  that request.
- **Residency.** The owned working-set control made 20 adjustments in
  position 2 and 100 in position 3. It never needed the 1 GiB minimum: the
  effective caps were 4.17 GiB and 3.53 GiB.

### Decision (predeclared rule)

- **Candidate qualifies at the 30 tok/s target (4.9K depth tier): yes.** Both
  candidate positions answered every request correctly with a natural stop.
  Neither was stopped, and pooled decode was 33.91 and 35.55 tok/s.
- **Candidate is an accepted speed change over the control: no, by rule.** Both
  control positions were stopped by the guard, and the rule requires no stopped
  position in either arm. The paired geometric ratio of 1.21 covers only the one
  matched request per pair that the control completed. It is reported, not used.
- **Why the control stops.** Upstream ignores `LLAMA_DIO_MAP_HOST`, so its host
  experts are private copies. Its private memory reaches about 12 GB, and the
  residency control cannot reclaim private pages fast enough (the same failure
  as screening run `172432`). The control cannot run under the saved guards on
  this host at all. The candidate's file-mapped host experts are exactly what
  makes the profile runnable.
- **When RAM is tight.** Dynamic residency keeps the model running, but slower:
  - 8.2 tok/s with 3.9 GiB available, through the controller
    (`180524_controller-mod05-check`).
  - 9.49 tok/s with about 5 GiB available and the primary shard on the SSD
    (`173930`).
  The owner judged the goal as "≥30 tok/s when RAM allows" (2026-12-12).

### Shipped configuration at depth, and through the controller (outside the AB/BA)

- **38.5K-token recall** (`185924_maphost-shipped-recall32k`, same engine,
  environment and arguments as candidate B): admitted with 7,094 MiB available,
  loaded in 12.2 s. The recall over 38,539 prompt tokens was correct, with a
  natural stop, prefill at 131.1 tok/s and decode at **35.28 tok/s**. No guard
  stop; lowest available RAM was 1,857 MiB; 15 residency adjustments.
- **Controller and OpenCode:** OpenCode CLI 2.4.6 with
  `-m interfence-engine/qwen4-35b-a3b-ud-iq1s-ihm-128k` ran session
  `ses_d93483700ffe63QXGZ5Qtrn3Co` and got back exactly `QWEN4-OPENCODE-OK`,
  finish `stop`, 107 s wall time including the cold load.
  - The controller reported `loaded=True` at 131,072 context, with allocation
    `llamacpp-dio-mapped-host-v1/mmap` and guard `ready`.
  - After `POST /v1/unload` it reported `loaded=False`, with nothing listening
    on 19082 and no `llama-server` process left.

# IHM Phase 2: Qwen4-35B-A3B UD-IQ1_S hybrid screening on the 16 GB host (2026-12-12)

This is a screening record, not an acceptance. It does not meet the matched
AB/BA protocol in [protocol.md](../protocol.md). Raw results stay private under
`artifacts/ihm-phase2/<run-id>/`, which holds `result.json`, `server.log` and
the answers.

## Setup

| Item | Value |
|---|---|
| Host | GTX 1660 Ti 6 GB (TU116, sm_75, no tensor cores), Ryzen 9 5900X, 16 GB DDR4-2133. Other workloads kept running per owner rule, including RetirementPlanning sessions running `cargo test`. |
| Owner constraint | 16 GB RAM, no hardware upgrade (2026-12-12) |
| Model | [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) `UD-IQ1_S`, revision `3260a77d6f04ad2a5b227b1915b6a1d148140fad`. Both shards verified by size and SHA-256 (`43560548...`, `419b9385...`). |
| Model storage | D: SSD for screening. The owned library F: is an HDD; see [Storage](#storage). |
| Engine A | Upstream llama.cpp `b13171` Windows CUDA 12.4 release. Hash-verified (`eeb76673...`, cudart `8c79a9b2...`). |
| Engine B | The same pinned source (`88405c1a`), built by [`build_ihm_llamacpp.ps1`](../../../scripts/runtime/build_ihm_llamacpp.ps1). Native `75-real` SASS, `GGML_CUDA_FORCE_MMQ=ON`, plus the opt-in [lazy-release patch](../../../scripts/runtime/patches/llamacpp-b13171-lazy-release.patch). Executable `e88a53c7...`. |
| Runner | [`ihm_screen.py`](../../../scripts/benchmarks/ihm_screen.py). Isolated port 18082, refuses if 19082 or 18082 is already serving. Admission check. Watchdog stops the server below the saved 200 MB interactive RAM floor and records a 10 s ring of system memory counters. Optional quiet-window admission. Optional saved-policy working-set control. |
| Requests | Temperature 0, top-k 1, seed 42, thinking on, reasoning budget 1536. Frozen prompts: arithmetic (`391`), `is_prime` code, and a synthetic log haystack with the code `ZX-4471-QK` at 70% depth. Correctness is an exact regex on the answer. |

## Findings, in the order they were found

1. **Default mmap load trips the guard.** With `--n-cpu-moe`, the CPU experts
   are registered as pinned `CUDA_Host`, and the GPU-bound tensors are read
   through the mapping into the working set. Available RAM fell from 5.4-5.6
   GiB to 0.1-0.7 GiB during load, and the guard stopped runs
   `104709`, `105054` and `105356`.
2. **`-lm dio` fixes the load spike.** Direct-I/O loading keeps GPU-bound
   tensors out of the working set, and the 10.73 GiB PLE table stays lazily
   mapped. After load, available RAM settles at about 1.0-1.3 GiB (`105445`).
3. **The release build has no native sm_75 code.** `cuobjdump` shows SASS for
   sm_86/sm_89 only and PTX for sm_75. Every kernel JIT-compiles on first use:
   - The first 13 prompt tokens took 28.9 s (`105842`).
   - The first batched 4K prefill stalled for over 190 s and was guard-stopped
     (`110228`).

   The native build (engine B) removes this.
4. **ubatch 256 stalls deep prefill on this host; 128 does not.** This was
   matched on engine B with one variable changed at a time:
   - ub 128 without release: 4,869-token recall passes (`115042`).
   - ub 256 with release: guard-stopped (`115142`).
   - ub 128 with release: passes (`114934`).
5. **The lazy-release patch is not needed up to 4.9K depth.** Decode was 41.2
   tok/s without it and 39.3 tok/s with it. It stays off by default.
6. **`--no-host` makes the experts pageable.** Prefill drops by about 14% (149
   to 128 tok/s at 4.9K) and decode is about the same. It is the only placement
   that lets Windows (and the saved residency control) reclaim expert pages
   under pressure.

## Results

All rows use UD-IQ1_S at 131,072 configured context (8K where stated), q4_0
KV, `--n-cpu-moe 28`, `-lm dio`, `-fa on`, `-t 12`, `--fit off`, and
`ub 128` unless stated. Decode and prefill rates are the engine's own
`timings` for that request.

| Run | Engine / host buffers | Depth (prompt tokens) | Correct | Prefill tok/s | Decode tok/s | Min available MiB |
|---|---|---:|---|---:|---:|---:|
| `110021` (8K, split 23, ub 256, q8_0 KV) | A / pinned | 38-51, x2 repeats | 4/4 | 43-81 | **pooled 41.49** (39.6-42.0) | 1,225 |
| `110134` (ub 256) | A / pinned | 38-51 | 2/2 | 12-63 | **pooled 38.23** | 738 |
| `115042` | B / pinned | 4,869 | yes | 149.2 | **41.22** | 1,497 |
| `115525` | B / `--no-host` | 51 + 4,869 | 2/2 | 29-128 | 35.91 / **37.14** | 899 |
| `115656` | B / `--no-host` | 19,304 | yes | 122.4 | **32.44** | 887 |
| `121122` | B / `--no-host` | 31,938 | yes | 117.8 | **31.55** | 380 |
| `122224` (quiet window, 64K target) | B / `--no-host` | 51; recall stopped at 18,445 | code yes; recall none | 24.7; recall 123.5 | 36.25; recall none | 157 (guard stop) |
| `124337` (library primary shard + SSD PLE) | B / `--no-host` | 51 + 4,869 | 2/2 | 25.7 / 128.5 | 36.73 / **35.23** | 623 |

The token counts were identical across repeats (deterministic at temperature
0). Load took 20.7-27.4 s from the D: SSD. VRAM in use was 5,719-5,795 MiB of
6,144 including the desktop. Every run retired cleanly with its port closed.

## Binding limit: host RAM headroom against concurrent workloads

Expert placement ends with about 0.9-1.5 GiB available on this host, against
the 200 MB stop. Deep prefill runs were stopped by allocation spikes outside
the engine:

- **`115236`** (16K, pinned): `link.exe` held 916 MiB at the trip. It came from
  a RetirementPlanning `cargo test` build (process chain recorded).
- **`121717`** (64K): system commit rose about 1.0 GiB within 0.75 s. The
  server's private bytes and working set were flat, and kernel pools were flat.
- **`122102`** (64K, with the saved-policy residency control): the control
  bounded the server to its 1 GiB minimum working set. Commit still rose about
  1.7 GiB within 2 s from outside, and available RAM fell from 1.2 GiB to 0.1
  GiB. Trimmed private pages must reach the pagefile before they count as
  available, so the control cannot absorb a sub-second spike.
- **`120015` and `120643`** (32K): the same pattern. WDDM shared GPU usage
  stayed at 144 MiB, which rules out GPU eviction.

The same 32K configuration passed in `121122` once no spike coincided. The
failure mode is coincidence with other workloads on a 16 GB machine, not the
engine's own growth.

## Storage

F: (`F:\Strata-data\models`, the owned library) is a WDC WD10EZEX HDD. Lazy PLE
reads are 16 random 72-byte rows per token, so every uncached row costs an HDD
seek.

- **Both shards on F:** `123507` (admitted at 7,144 MiB in a quiet window)
  decoded the code answer at **11.2-11.9 tok/s** and loaded in 69.9 s. The
  same configuration from the SSD decodes at about 36 tok/s. The run was then
  ended by an external spike (commit +0.8 GiB in 1.25 s).
- **Primary shard on F:, PLE shard on the D: SSD:** `124337` used `--shard`,
  which upstream supports ("given path wins, splits can be in different
  dirs"). It decoded at 36.73 / 35.23 tok/s, prefilled at 128.5 tok/s, and the
  recall answer was correct. Load took 66.9 s; shard 1 is read once from the
  HDD with direct I/O.

The adopted layout follows from this:

- The primary `-m` shard stays in the owned library, which satisfies the
  controller's `profile_in_library` check.
- Only the lazily read PLE shard lives on the SSD at
  `D:\Codex\strata\models-ssd\unsloth-Qwen4-35B-A3B-GGUF-3260a77d\`.
- `nvidia_models.guarded_plan` verifies that shard by size and SHA-256 at its
  `--shard` path.

The redundant copies (the PLE shard on F: and the primary shard on D:) were
deleted.

Admission: this placement needs about 5.5-5.9 GiB of working set. A load
admitted at 4.2 GiB available (`123339`) was stopped by the guard during load.
Loads are admitted at 6.5 GiB or more available.

## Decision for Phase 3 onward

- **Short to 32K depth: met in screening.** At 131,072 configured context,
  decode is at least 30 tok/s at every depth that completed, with correct
  recall:
  - 36-41 tok/s up to 4.9K tokens.
  - 32.4 tok/s at 19.3K tokens.
  - 31.6 tok/s at 31.9K tokens.

  Decode falls with depth, so 30 tok/s is not expected much beyond about 35K.
- **64K and near 128K: not demonstrated on this 16 GB host while the owner's
  other workloads run.**
  - Deep prefill takes 5 to 15 minutes at 115-125 tok/s.
  - Every deep attempt (`120015`, `120643`, `121717`, `122102`, `122224`) was
    stopped by an external allocation spike at the 200 MB floor.
  - The guard is not weakened. The memory is owned by other workloads that the
    rules keep running.
- **Phase 3 levers tried:**
  - Lazy-release patch: no working-set growth with depth to remove.
  - `-lm mmap` file-backed experts: load collapse not attributed to the
    process.
  - Saved-policy working-set bound: cannot free private pages within a
    sub-second spike.

  None of these creates the 1-2 GiB of standing headroom that deep runs need.
- **Next:**
  - Controller integration (MOD-05, `--shard` layout) and a live check through
    the controller.
  - Matched AB/BA qualification at 131,072 configured context, depths reported
    separately.

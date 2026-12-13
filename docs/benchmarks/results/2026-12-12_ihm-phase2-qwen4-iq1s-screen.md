# IHM Phase 2: Qwen4-35B-A3B UD-IQ1_S hybrid screening on the 16 GB host (2026-12-12)

This is a screening record, not an acceptance. It does not meet the matched
AB/BA protocol in [protocol.md](../protocol.md). Raw results stay private under
`artifacts/ihm-phase2/<run-id>/`, which holds `result.json`, `server.log` and
the answers. Every run, including every failure, is listed in
[All runs](#all-runs).

## Setup

| Item | Value |
|---|---|
| Host | GTX 1660 Ti 6 GB (TU116, sm_75, no tensor cores), Ryzen 9 5900X, 16 GB DDR4-2133. Other workloads kept running per owner rule, including RetirementPlanning sessions running `cargo test`. |
| Owner constraint | 16 GB RAM, no hardware upgrade (2026-12-12) |
| Model | [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF) `UD-IQ1_S`, revision `3260a77d6f04ad2a5b227b1915b6a1d148140fad`. Both shards verified by size and SHA-256 (`43560548...`, `419b9385...`). |
| Model storage | Screening used the D: SSD for both shards. The final layout is in [Storage](#storage). |
| Engine A | Upstream llama.cpp `b13171` Windows CUDA 12.4 release. Hash-verified (`eeb76673...`, cudart `8c79a9b2...`). |
| Engine B | The same pinned source (`88405c1a`), built by [`build_ihm_llamacpp.ps1`](../../../scripts/runtime/build_ihm_llamacpp.ps1). Native `75-real` SASS, `GGML_CUDA_FORCE_MMQ=ON`, plus the opt-in [lazy-release patch](../../../scripts/runtime/patches/llamacpp-b13171-lazy-release.patch). Executable `e88a53c7...`. The patch was applied to the source before `llama.dll` was compiled. That build ran before the script gained its patch step, so `build-manifest.json` records the patch afterwards, with its SHA-256 and the `LLAMA_LAZY_RELEASE` string found in `llama.dll` `e3e7a9f0...`. |
| Runner | [`ihm_screen.py`](../../../scripts/benchmarks/ihm_screen.py). Isolated port 18082; refuses 19082 as its own port. Refuses if 19082 or 18082 is already serving, and stops its server if 19082 starts serving mid-run (checked once per second). Refuses admission when commit headroom is below the saved commit stop. Admission check. Watchdog stops the server below the RAM floor (default 200 MiB; refused if below the saved interactive `ram_stop_bytes`) or the saved commit stop. Records a 10 s ring of system memory counters. Optional quiet-window admission. Optional saved-policy working-set control. Runs made with the runner as revised after review also record the effective guards and `LLAMA_LAZY_RELEASE` / `CUDA_CACHE_MAXSIZE` in `result.json`. Every run listed here predates that revision and records neither; for these the release setting is stated in the run name and in this record (off unless the name says `release`). |
| Requests | Temperature 0, top-k 1, seed 42, thinking on, reasoning budget 1536. Frozen prompts: arithmetic (`391`), `is_prime` code, and a synthetic log haystack with the code `ZX-4471-QK` at 70% depth. Correctness is a regex on the final answer: the exact number, the needle, or a `def is_prime(n` signature. The code is not executed. |

## Findings, in the order they were found

1. **Default mmap load leaves too little RAM.** With `--n-cpu-moe`, the CPU
   experts are overridden to pinned `CUDA_Host`, and the GPU-bound tensors are
   read through the mapping into the working set.
   - `104709` (engine A, split 28) loaded in 34.6 s with only 727 MiB
     available afterwards, and was stopped in its first request.
   - `105054` (`--no-host`, admitted at 6,340 MiB) and `105356` (split 23,
     admitted at 5,641 MiB) were stopped during load. In `105356`, available
     RAM fell from 5.6 to 0.13 GiB in 11 s while the server's private bytes
     were 459 MiB.
2. **`-lm dio` fixes the load spike.** Direct-I/O loading keeps GPU-bound
   tensors out of the working set, and the 10.73 GiB PLE table stays lazily
   mapped. After load, about 1.0-2.1 GiB stays available (`105445` 1,156 MiB;
   `110021` 2,094 MiB).
3. **The release build has no native sm_75 code.** `cuobjdump` shows SASS for
   sm_86/sm_89 only and PTX for sm_75. Every kernel JIT-compiles on first use:
   - The first 13 prompt tokens took 28.9 s (`105842`).
   - `105527` and `105721` were stopped during their first requests. The server
     held about 10.8 GiB of private bytes, available RAM fell to 161 and 28
     MiB, and neither run completed an answer.
   - The first batched 4K prefill made no progress and was stopped about 189 s
     after load (`110228`).

   The native build (engine B) removes the JIT.
4. **ubatch 256 stalls deep prefill on this host; 128 does not.**
   - Engine B with ub 256 was stopped during the 4.9K recall prefill at about
     190 s after load (`114435`).
   - ub 256 with release on was stopped as well (`115142`).
   - ub 128 passes with release off (`115042`) and with release on (`114934`).
5. **The lazy-release patch is not needed up to 4.9K depth.** Decode was 41.2
   tok/s with release off and 39.3 tok/s with it on. Deeper runs show no
   working-set growth for it to remove: Windows trims the server from 5.9 to
   4.5 GiB during the 32K run (`121122`). It stays off by default.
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
| `110021` (8K, split 23, ub 256, q8_0 KV) | A / pinned | 38-51, x2 repeats | 4/4 | 43-81 | **pooled 41.49** (39.6-42.0) | 1,224 |
| `110134` (ub 256) | A / pinned | 38-51 | 2/2 | 12-63 | **pooled 38.23** | 738 |
| `115042` | B / pinned | 4,869 | yes | 149.2 | **41.22** | 1,496 |
| `115525` | B / `--no-host` | 51 + 4,869 | 2/2 | 29-128 | 35.91 / **37.14** | 899 |
| `115656` | B / `--no-host` | 19,304 | yes | 122.4 | **32.44** | 887 |
| `121122` | B / `--no-host` | 31,938 | yes | 117.8 | **31.55** | 379 |
| `122224` (quiet window, 64K target) | B / `--no-host` | 51; recall stopped at 18,445 | code yes; recall none | 24.7; recall 123.5 | 36.25; recall none | 156 (guard stop) |
| `124337` (library primary shard + SSD PLE) | B / `--no-host` | 51 + 4,869 | 2/2 | 25.7 / 128.5 | 36.73 / **35.23** | 623 |

The token counts were identical across repeats (deterministic at temperature
0). Load took 20.7-27.4 s from the D: SSD and 66.9-69.9 s when the primary
shard is on the F: HDD. VRAM in use, including the desktop:

| Configuration | VRAM in use (MiB) |
|---|---:|
| Engine A, split 28 at 8K | 5,031 |
| Engine A, split 23 at 8K | 5,719-5,745 |
| Engine A at 131,072 | 5,795 |
| Engine B at 131,072 | 5,795-5,822 |

The total is 6,144 MiB. Every run that started a server retired cleanly with
its port closed.

## Binding limit: host RAM headroom against concurrent workloads

Expert placement ends with about 0.9-2.1 GiB available after load on this
host, against the 200 MiB floor. Deep prefill runs were stopped by allocation
spikes outside the engine:

- **`115236`** (16K, pinned): `link.exe` held 916 MiB at the trip, per the
  trip's large-holder list. A live process inspection at the time traced it
  to a RetirementPlanning `cargo test` build. That inspection is not stored
  in the run directory.
- **`121717`** (64K): system commit rose about 1.0 GiB in about 1 s
  (29,409 MiB at 78.63 s, 30,415 MiB at 79.64 s). The server's private bytes
  and working set were flat, and kernel pools were flat.
- **`122102`** (64K, with the saved-policy residency control): the control
  bounded the server to its 1 GiB minimum working set. Commit still rose about
  1.5 GiB in 2 s from outside, and available RAM fell from 1.2 GiB to 0.1 GiB.
  Trimmed private pages must reach the pagefile before they count as
  available, so the control cannot absorb a sub-second spike.
- **`120643`** (32K): the side sampler showed WDDM shared GPU usage steady at
  144 MiB, which rules out GPU eviction. Available RAM dropped below the floor
  in under a second.
- **`120015`** (32K): ran on the runner before it had the ring buffer, so it
  has no fast samples. Its attribution to an external spike is inferred from
  the same timing (server working set flat, then a sudden drop).
- **`122224`** (64K, quiet-window admission): commit rose about 0.9 GiB in 1 s
  (30,198 MiB at 194.77 s, 31,146 MiB at 195.77 s) and about 1.5 GiB over
  3.8 s, at 18,445 prompt tokens. `SearchFilterHost.exe` held 702 MiB at the
  trip.

The same 32K configuration passed in `121122` once no spike coincided. The
failure mode is coincidence with other workloads on a 16 GB machine, not the
engine's own growth.

**Correction (2026-12-12, after Phase 2).** Later diagnosis weakens the
"outside the engine" attribution. Only `115236` (a named `link.exe` holder) and
`122224` (`SearchFilterHost.exe`) have a named external holder. For the others,
flat server private bytes do not rule out the engine, for three reasons:

- On Windows the CUDA backend pins the memory-mapped model by default
  (`GGML_CUDA_REGISTER_HOST`, `ggml-cuda.cu:173-181`). That is driver-locked
  memory, and it is not counted in the server's private bytes.
- In `-lm mmap` mode, uploading GPU weights from the mapping costs about their
  size in system RAM for a short time (`171844`: -3.7 GiB, recovering at about
  170 MiB/s).
- A first-batch transient of about +2.7 GiB was seen inside the server process.

Those runs are therefore best read as "a sub-second commit or available-RAM
drop of unproven origin, possibly GPU-driver-side". The shipped configuration
removes the two known engine-side sources: `GGML_CUDA_REGISTER_HOST=0`, and
file-mapped host experts with `--no-op-offload`, using adapter
`llamacpp-dio-mapped-host-v1`. See the
[qualification record](2026-12-12_ihm-qualification.md).

## Storage

F: (`F:\Strata-data\models`, the owned library) is a WDC WD10EZEX HDD. Lazy PLE
reads are 16 random 72-byte rows per token, so every uncached row costs an HDD
seek.

- **Both shards on F:** `123507` (admitted at 7,144 MiB) was stopped by the
  guard during its code answer, so the answer is partial and the run has no
  `timings`. Its decode rate comes from the server log's in-progress
  `print_timing` lines: cumulative 11.20-11.41 tok/s, and 10.58-11.91 tok/s
  over 3-second windows. The same configuration from the SSD decodes at about
  36 tok/s.
- **Primary shard on F:, PLE shard on the D: SSD:** `124337` used `--shard`,
  which upstream supports ("given path wins, splits can be in different
  dirs"). It decoded at 36.73 / 35.23 tok/s, prefilled at 128.5 tok/s, and the
  recall answer was correct.

The layout adopted at the end of Phase 2 kept the primary `-m` shard in the
owned library and only the lazily read PLE shard on the SSD.

**Superseded by owner decision (2026-12-12, after Phase 2).** Both Qwen4 shards
live on an SSD at
`D:\Interfence-data\models\unsloth-Qwen4-35B-A3B-GGUF-3260a77d\`, as a
documented exception to the F: library rule. The reason: dynamic residency
re-reads expert pages from the file when RAM is tight, which runs at 3.1 tok/s
from the HDD against 9.49 tok/s from the SSD (`172851`, `173930`). The F:
copies were deleted.

Verification of the `--shard` path at launch is part of the controller
integration (MOD-05, `scripts/runtime/nvidia_models.py`), committed
separately under the Phases 3-6 card.

Admission: this placement needs about 5.5-5.9 GiB of working set. A load
admitted at 4,214 MiB available (`123339`) was stopped by the guard during
load. The later library runs used `--admit-ram-mib 6500`. The runner's own
default admission is 2 GiB, a generic minimum, not this placement's
requirement.

## Decision for Phase 3 onward

- **Short to 32K depth: met in screening.** At 131,072 configured context,
  decode is at least 30 tok/s at every depth that completed, with correct
  answers:
  - 33.9-41.5 tok/s up to 4.9K tokens. The low end is two short arithmetic
    answers: 33.94 in `114435` and 35.04 in `110134`.
  - 32.4 tok/s at 19.3K tokens.
  - 31.6 tok/s at 31.9K tokens.

  Decode falls with depth, so 30 tok/s is not expected much beyond about 35K.
- **64K and near 128K: not demonstrated on this 16 GB host while the owner's
  other workloads run.** This Phase 2 result is superseded for near-128K: the
  shipped mapped-host profile later decoded 120,358 tokens at 33.13 tok/s, and
  121,037 tokens at 31.32 tok/s through OpenCode. See the
  [qualification record](2026-12-12_ihm-qualification.md), section "About
  120K filled context, owner requirement".
  - Deep prefill takes about 5 minutes for 32K and about 19 minutes for 128K,
    at 115-125 tok/s.
  - Every deep attempt (`120015`, `120643`, `121717`, `122102`, `122224`) was
    stopped by an allocation spike at the 200 MiB floor.
  - The guard is not weakened. The memory is owned by other workloads that the
    rules keep running.
- **Phase 3 levers tried:**
  - Lazy-release patch: no working-set growth with depth to remove.
  - `-lm mmap` file-backed experts with the residency control (`122740`):
    available RAM fell 7.2 to 2.0 GiB in 10 s with the server working set at
    409 MiB, the control never engaged, and the run was stopped during load.
  - Saved-policy working-set bound (`122102`): cannot free private pages
    within a sub-second spike.

  None of these creates the 1-2 GiB of standing headroom that deep runs need.

## All runs

Engine A is the upstream release (PTX-only sm_75). Engine B is the native
sm_75 build. "Stop" means the guard stopped the server, and the time is
seconds after the server started. Minimum available is floored to whole MiB.

| Run | Engine | Configuration | Outcome | Min available MiB |
|---|---|---|---|---:|
| `104709` | A | 8K split 28, mmap, pinned | loaded (34.6 s, 727 MiB after load); stopped in first request | 195 |
| `104844` | A | same, load only | loaded 25.4 s | 978 |
| `104920` | A | same, load only, verbose | loaded 33.4 s | 270 |
| `105022` | A | split 28 `--no-host` | refused at admission (1,133 MiB) | none |
| `105054` | A | split 28 `--no-host` mmap | stopped during load | 194 |
| `105356` | A | split 23 mmap | stopped during load (11.1 s) | 133 |
| `105445` | A | split 23 dio, load only | loaded 26.4 s | 988 |
| `105527` | A | split 23 dio, thinking | stopped in first request (68.5 s), JIT | 161 |
| `105721` | A | split 23 dio, short | stopped in first request (55.2 s), JIT | 28 |
| `105842` | A | split 23 dio, short | code correct, 39.25 tok/s; prefill 1.75 tok/s (JIT) | 1,723 |
| `110021` | A | 8K split 23 dio, 2 repeats | 4/4 correct, pooled 41.49 | 1,224 |
| `110134` | A | 128K q4_0 split 28 dio | 2/2 correct, pooled 38.23 | 738 |
| `110228` | A | 128K, 4K recall, ub 256 | stopped (210.8 s), prefill made no progress (JIT) | 144 |
| `114435` | B | 128K, 4K recall, ub 256 | arith/code correct (33.9/36.1); recall stopped (215.6 s) | 97 |
| `114842` | B | 2K recall, release on, ub 128 | correct, 36.0 | 1,487 |
| `114934` | B | 4K recall, release on, ub 128 | correct, 39.29 | 1,471 |
| `115042` | B | 4K recall, release off, ub 128 | correct, 41.22 | 1,496 |
| `115142` | B | 4K recall, release on, ub 256 | stopped (38.7 s) | 187 |
| `115236` | B | 16K recall, pinned | stopped (125.6 s) at 14,349 tokens; `link.exe` 916 MiB | 149 |
| `115525` | B | 4K recall, `--no-host` | 2/2 correct, 35.91 / 37.14 | 899 |
| `115656` | B | 16K recall, `--no-host` | correct at 19,304 tokens, 32.44 | 887 |
| `120015` | B | 32K recall, `--no-host` | stopped (279.1 s) at 28,685 tokens | 156 |
| `120643` | B | 32K recall + side sampler | stopped (196.5 s) at 18,445 tokens | 145 |
| `121122` | B | 32K recall, ring buffer | correct at 31,938 tokens, 31.55 | 379 |
| `121717` | B | 64K recall | stopped (79.7 s), external commit spike | 146 |
| `122102` | B | 64K recall + residency | stopped (33.0 s), external commit spike | 96 |
| `122224` | B | 64K recall, quiet window | code correct 36.25; recall stopped (198.2 s) at 18,445 tokens | 156 |
| `122740` | B | 4K recall, mmap + residency | stopped during load (11.1 s) | 87 |
| `123339` | B | 4K recall, both shards on F: HDD | admitted at 4,214 MiB; stopped during load | 87 |
| `123507` | B | same, admit 6,500, quiet window | partial code answer at about 11.4 tok/s (log); stopped (90.4 s) | 181 |
| `124337` | B | primary F: + PLE SSD `--shard` | 2/2 correct, 36.73 / 35.23 | 623 |

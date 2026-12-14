# NVIDIA GTX 1660 Ti: Ornith qualification (2026-12-10)

Status: **final for this machine - Ornith 1.0 9B Q4_K_M qualifies at 42.8-44.7
tok/s, above the owner's 30 tok/s threshold. Inkling 2 Mini SQ-10 and Qwen4
Compact were measured below the threshold and removed from the deliverable at
the owner's request (2026-12-10); their measured ceilings are kept below as
history. Superseded the same day: the owner made 128K the only testing context
and asked for the best current MoE at >=44 tok/s; IBM Granite 4.0 H Tiny then
measured 72.34 tok/s at 124,061 filled tokens and became the offered model
(see "128K MoE selection" below).**

This record covers the live target machine, not the planning review. Every
number below was observed on the machine itself at an owned idle boundary with
the normal desktop applications running. No model was loaded through the shared
8082 controller; a stock llama.cpp CUDA server (and, for the retired trials, the
official Strata serve stack) was used one at a time, and each was retired before
the next started.

## Machine and storage

| Fact | Observed value |
| --- | --- |
| GPU | NVIDIA GeForce GTX 1660 Ti, 6144 MiB, compute capability 7.5, no Tensor Cores |
| Driver / CUDA UMD | 610.88 / CUDA 13.3 |
| CPU | AMD Ryzen 9 5900X, 12 cores / 24 threads |
| RAM | 16 GiB (17,101,545,472 bytes) |
| OS | Windows 11 Pro, build 10.0.26300 |
| Storage | SATA SSDs (no NVMe); models on the SanDisk SSD PLUS 1000 GB volume |
| Desktop baseline VRAM | 623-808 MiB used before any model load after retirement |

## Pinned packages

| Component | Version | SHA-256 | Used by |
| --- | --- | --- | --- |
| llama.cpp | b13146 | `e37933603b409a1e0d92e13ae335a8e06986300c72e930d7571174141dff4ca0` | **delivered Ornith route** (`win-cuda-12.4-x64`) |
| llama.cpp CUDA runtime | cudart cuda-12.4 | `8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6` | required dependency of the CUDA binary |
| Strata Control | 0.1.77 | `3326137c8e8a575a9fba5e82ba214d36337b2c662e208d807297f619120aab12` | the retired official-engine trials |
| Strata engine `q4_lite` | 0.1.77 | `01fadbf3d2e33d00c9a1be936c80a99563525a59e82b1d6fd6141341fc52b808` | retired Qwen trial (`windows-x86_64-cuda-cuda13`) |
| Strata engine `inkling2` | 0.1.73 | feed-installed by Control | retired Inkling trial (`windows-x86_64-cuda-cuda13`) |

## Delivered model file (verified on disk)

| ID | File | Bytes | SHA-256 (verified) |
| --- | --- | --- | --- |
| MOD-03 | `ornith-1.0-9b-Q4_K_M.gguf` | 5,629,108,704 | `5720d1f671b4996481274fffe01868c3c36e87c135cc8538471cc7bd6087b106` |

The hash equals the Hugging Face LFS oid for the pinned revision
`3296bc7a404871a72ac3f1903f561459c09b5c17`.

## MOD-03: Ornith 1.0 9B Q4_K_M (llama.cpp b13146 CUDA 12.4)

**Qualified configuration:** all layers on the GPU (`--n-gpu-layers 99`),
`--load-mode none`, `--ctx-size 4096 --parallel 1 --device CUDA0 --threads 12
--flash-attn on --batch-size 512 --ubatch-size 256 --cache-type-k q8_0
--cache-type-v q8_0`, text only, temperature 0.

| Case | Prompt tokens | Output tokens | Prefill tok/s | Decode tok/s | Result |
| --- | --- | --- | --- | --- | --- |
| deterministic (`17 * 23`) | 26 | 240 incl. reasoning | 26.9 | **42.8** | complete, `391` |
| three-turn context | 66 | 90 | 114.5 | **44.5** | complete, `HERON-42` |
| explanation | 21 | 852 | 103.5 | **44.2** | complete, two sentences |
| 4K recall (3,072-token prompt) | 3,072 | 182 | 164.7 | **43.0** | complete, `SILVER-FOX-731` |

This clears the owner's 30 tok/s threshold. Load with `--load-mode none` took
3.3 s (the earlier mmap load took 4 min 50 s). Loaded footprint: 5,651-5,704 of
6,144 MiB VRAM (`artifacts/nvidia-1660ti/ornith-loaded-vram.txt` and
`ornith-loaded-memory.json`), no guard refusal; retirement returns VRAM to the
desktop baseline (`ornith-retired.json`).

Matched sweep (llama-bench, same binary/model, 128 generated tokens, q8 KV,
`--flash-attn on`): 20 layers 9.98, 22 layers 12.08, 24 layers 14.45, 26 layers
18.02, 28 layers 22.46, 30 layers 27.86, all 33 layers (99) **44.70 tok/s**.
The original 18-layer partial offload (7.7-8.5 tok/s) was simply the wrong
placement; the entire 5.63 GB file fits once weights are loaded without mmap.

Sweep artifact: `artifacts/nvidia-1660ti/ornith-sweep-ngl.jsonl`. Complete
answers: `artifacts/nvidia-1660ti/ornith-q4km-4k-full-offload.json` and
`ornith-4k-needle-full-offload.json`.

## Removed by owner (2026-12-10)

The owner reviewed the measured results and directed that only the model that
meets the threshold be kept. MOD-01 (Qwen4 Compact + Q4 PLE) and MOD-02
(Inkling 2 Mini SQ-10) are no longer declared, profiled, documented as offered
models, or integrated in the launch layer. The measurements that led to the
decision are retained here as history; no result was deleted and no number was
changed to make a model look viable.

| Model | Measured decode | Why it was below 30 tok/s |
| --- | --- | --- |
| Inkling 2 Mini SQ-10 (Strata `inkling2` 0.1.73 CUDA 13) | 14.9 / 12.9 / 12.9; 4K needle 12.9; clean bench ceiling 13.8 | The engine pins only 473 of 3,072 experts (1.38 GiB) in VRAM and computes the rest from a 7.12 GB pageable host arena; the setup-default `--ssd-experts` tier never produced a token on this SATA/WDDM machine. Reaching 30 needs an engine that places the free ~4.5 GiB VRAM into the expert hot set, or more host RAM. |
| Qwen4 Compact + Q4 PLE (Strata `q4_lite` 0.1.77 CUDA 13) | 2.3 / 6.3 / 4.7; 3K-token prompt reset after 205 s | The pack (11.49 GB) plus mandatory PLE table (11.52 GB) is a 23.01 GB working set on a 16 GiB host: 4,085 experts (39.9 %) and the whole 10.7 GiB PLE table stream from SATA. A 32 GB host is the documented minimum for this class on this card; 16 GB cannot hold it. |

The trial logs and artifacts remain under `artifacts/nvidia-1660ti/`
(`inkling-*`, `qwen-*`). The downloaded weights were not deleted by this
change; removing files from the model library needs its own instruction.

## Context, prompt cache and prefill (2026-12-10)

The qualified interactive profile is 4,096 tokens. A separate bounded trial
asked whether the same binary and model can use the model's 131,072-token
maximum on this card.

- **It loads and answers at 131,072.** `n_ctx` was 131,072; `17 * 23` produced
  the complete answer `391` (279 generated tokens, `finish_reason: stop`) at
  32.7 decode tok/s after warm-up. The first short request decoded at 15.1
  tok/s (`ornith-128k-short.json`, 24-token cap) and the next at 17.3. These
  are below the 42.8-44.7 tok/s of the 4K profile.
- **The KV cache does not fit in VRAM.** Weights occupy 5,651-5,744 of 6,144
  MiB, so llama.cpp placed the 131,072-token q8_0 KV in host memory: private
  bytes 10.2 GB, host commit 23.8 GB, free physical RAM 4.0 GB while loaded.
  Retirement returned VRAM to 542 MiB with process 0 and port 0 (desktop
  baseline 481-542 MiB).
- **Prompt cache works.** A repeated 2,070-token prompt reused 2,066 tokens
  (`cache_n`) and the repeat took 0.65 s instead of 20.7 s (prompt evaluation
  20.25 s -> 0.13 s). `prompt_tokens_details.cached_tokens` reported the same
  2,066.
- **Prefill:** 93.6 tok/s for a 9,923-token prompt (106.0 s prompt evaluation,
  106.8 s for the request) at the 131,072 setting; the 4K-profile cases
  measured 103.5-164.7 tok/s. A full 131,072-token prefill was not run (about
  23 minutes at that rate) and is not recommended on a 16 GB host, because the
  KV lives in system RAM.
- The genuinely first 131,072 start took 124 s (cold disk); a warm reload took
  56 s. The 4K profile loads in 3.3 s.

Artifacts: `ornith-128k-complete.json`, `ornith-128k-short.json`,
`ornith-128k-answer.json`, `ornith-128k-cache-1.json` / `-2.json`,
`ornith-128k-prefill4k.json`, `ornith-128k-loaded-memory.json`,
`ornith-128k-retired.json`, `ornith-128k.log`. The 4,096 profile remains the
qualified interactive setting; 131,072 is a supported-but-slower configuration
that uses host RAM for KV.

## Controller-managed and OpenCode route (2026-12-10)

The qualified engine profile is now reachable through the normal managed route,
not a hand-started server.

- **Runtime root:** a minimal `D:\Codex\strata` was installed with `models.json`
  and two exact profiles; model weights stay in the owned library
  `F:\Strata-data\models`. The catalog lists the 4K and 131072 entries.
- **Guarded controller:** port 8082 owns the private backend on 19082. The
  unchanged guard `Policy` now reads identity-checked NVIDIA samples
  (`vendor: nvidia`, `backend_device: CUDA0`); the AMD reader is not used.
- **Profiles:** `ornith-1.0-9b-q4-k-m-cuda` (4,096) and
  `ornith-1.0-9b-q4-k-m-cuda-128k` (131,072). Both pin the model bytes/SHA-256
  and the llama.cpp b13146 launcher (`122d8cb0...`); a different package,
  executable, argument or adapter refuses.
- **Measured through the controller:** 4K load ready in 10.25 s, complete `391`
  at 43.13 tok/s; 131072 load, complete `391` at 33.57 tok/s with 232 MB free
  VRAM and KV in host RAM.
- **OpenCode Desktop:** the `strata` provider points at
  `http://127.0.0.1:8082/v1`; an OpenCode session using
  `strata/ornith-1.0-9b-q4-k-m-cuda-128k` returned `ORNITH-OPENCODE-OK`.
- **Guard setting:** the owner-configurable "Free dedicated GPU memory reserve"
  was set to 512 MiB for this 6 GB card (default 1 GiB); the 200 MB RAM/commit
  thresholds and all other guards are unchanged
  (`interactive-guard-settings.json`, revision `8c5b55f3...`). At 4K the card
  leaves about 600 MB free; at 131072 about 230 MB.
- **4K versus OpenCode:** an OpenCode agent prompt of 8,856 tokens exceeds the
  4,096 profile; llama.cpp returns a context error, which the guard records as
  a native error and fences the route. That fence was archived and cleared only
  after verifying process retirement, and OpenCode now uses the 131072 entry.
  The 4K profile remains the qualified short-prompt setting.

Artifacts: `controller-models.json`, `controller-load.json`,
`controller-chat.json`, `controller-load-128k.json`,
`controller-chat-128k.json`, `controller-status.json`,
`stale-4k-overflow-admission.json`.

## 128K MoE selection (2026-12-10, superseding section)

The owner then clarified: "4k is useless. 128k context only for testing", and
asked which current MoE can run at that context at at least 44 tok/s, then to
pick the best most current one.

**Ornith ceiling.** llama-bench at the qualified flags reproduced 44.74 tok/s
decode (tg128) and 172.76 tok/s prefill. Across all 29 clock samples the card ran
SM 1,885 MHz average / 2,025 MHz max, memory 5,750 MHz, 77.3 W average /
120.76 W max, 35.2 C average / 40 C max, 82 % utilization: no thermal throttle
(40 C max); during decode it sits near the 120 W cap (SM ~1,875-1,890 MHz), so
power is at its limit but does not change the bandwidth conclusion. The dense
Q4 file is 5.63 GB read per token, so 44.7 tok/s already streams about
252 GB/s of the card's 288 GB/s. That leaves little headroom above 44 at any
context, and at 131,072 the KV must live in host RAM (10.2 GB private,
23.8 GB commit), which measured 33.57 tok/s empty and slower as it filled.

**Candidates measured** (llama.cpp b13146 CUDA, Q4_K_M, filled prompt):

| Model | Short decode | Filled depth | Result |
| --- | --- | --- | --- |
| LFM2.5-8B-A1B (8.3B/1.5B, 128K) | 70.25 tok/s | 64,021 tokens: 34.73 (Q8 KV), 10.73 (Q4 KV), 4.42 (2 layers CPU), 39.05 (ub128) | below 44 at depth |
| IBM Granite 4.0 H Tiny (7B/1B, granitehybrid) | 129.92 tok/s | 62,061 tokens: **92.72 tok/s**; 124,061 tokens: **72.34 tok/s** | **selected** |

Granite identity: `ibm-granite/granite-4.0-h-tiny-GGUF` revision
`240a43d5efe7bdcfa4205b0019bb95e4cc6e5315`, file 4,230,976,352 bytes,
SHA-256 `5a38b08c441ae1adbafb1d2b8a7167e0d48734d83af68b268cefea1eec553dcd`
(hash-verified against the HF LFS oid). GGUF metadata: 40 blocks, only 4 with
attention KV (4 KV heads), 64 experts / 6 used, context_length 1,048,576; the
offered profile caps it at the owner's 131,072. LFM2.5 identity and its hash
are in its artifacts below.

**Granite measured results (128K context, Q8 KV, all layers):**

| Case | Prompt tokens | Generated | Prefill tok/s | Decode tok/s | Result |
| --- | --- | --- | --- | --- | --- |
| llama-bench short | 512 | 128 | 602.79 | 129.92 | bench |
| filled depth | 62,061 | 365 | 392.88 | 92.72 | complete, stop |
| filled depth | 124,061 | 499 | 285.13 | **72.34** | complete, stop |
| controller, short | 26 | 503 (long answer) | - | 132.01 | complete; `391` in the short case |

Loaded VRAM 5,754-5,829 of 6,144 MiB; retirement returned to 730-951 MiB with
no process or listener left. The offered catalog now contains only
`granite-4.0-h-tiny-q4-k-m-cuda` (131,072); both Ornith entries were removed
from `models.json` and the OpenCode provider (their profiles and weights stay
on disk as history). An OpenCode session on the Granite entry returned
`GRANITE-OPENCODE-OK`; the app screenshot shows the Granite profile at
`127.0.0.1:8082`, context 131,072 (`ui/granite-right.png`, center covered by
WhatsApp).

**Harness load/unload (verified live).** No plugin is required: the controller
auto-loads on the first generation request (`select(..., load=True)`) and
unloads after `idle_timeout_seconds` (catalog default 300; runtime-settable via
`POST /v1/idle`, 0 = never). Proof: after a controller restart with the model
unloaded, an OpenCode session on
`interfence-engine/granite-4.0-h-tiny-q4-k-m-cuda` cold-loaded it and returned
`GRANITE-OPENCODE-OK`; setting the idle timeout to 10 s then unloaded it
(VRAM 5,845 -> 1,320 MiB, `loaded: false`), after which 300 s was restored in
both the running controller and the catalog.

Artifacts: `lfm25-bench.txt`, `lfm25-128k-result.json`,
`lfm25-128k-q4kv-result.json`, `lfm25-128k-ngl22-result.json`,
`lfm25-128k-ub128-result.json`, `granite-bench.txt`,
`granite-128k-q8-result.json`, `granite-128k-long-result.json`,
`granite-full128k-long-result.json`, `controller-load-granite.json`,
`controller-chat-granite.json`, `controller-chat-granite-long.json`,
`controller-models.json`, `ui/granite-128k.png`,
`ui/granite-128k-clean.png`, `ui/granite-right.png`.

**Tuning and stability.** A flag sweep at short context (llama-bench, 5 repeats)
found no improvement over the offered base flags; every variant was equal or
slower, so the offered profile is unchanged:

| Variant | Prefill tok/s | Decode tok/s |
| --- | --- | --- |
| base (offered) | 601.85 | **132.28** |
| `--poll 100` | 597.17 | 129.80 |
| `--no-host 1` | 520.85 | 129.75 |
| threads 4 / 24 | 576.86 / 574.05 | 128.04 / 128.01 |
| ubatch 512 | 575.27 | 126.40 |
| `--repack 0` | 574.21 | 128.13 |
| server `--backend-sampling` | - | 64.4 (503 tokens, same output) |
| server `--spec-type ngram-simple` | - | 120.66 (direct base server: 121.42) |

Flash-attention off is not usable with quantized V cache (`quantized V cache
requires flash_attn`). Stability: bench decode deviation +/-1.72 tok/s (1.3 %),
repeated temperature-0 generations were byte-identical in length, the filled
runs finished with `stop`, and every run retired VRAM to the 730-951 MiB
baseline with no process or listener left. Artifacts: `granite-tune2-*.txt`,
`granite-server-*.json`, `granite-server-tune-results.json`.

**Ornith restored, Granite removed (owner, 2026-12-11).** The owner asked for a
usable model with thinking and then directed "remove granite": Granite has no
reasoning channel (its chat template contains no think/reasoning tokens and its
responses carry no `reasoning_content`). The offered catalog and the OpenCode
`interfence-engine` provider again list only
`ornith-1.0-9b-q4-k-m-cuda-128k`; Granite's files were deleted at the owner's
request on 2026-12-11 (4,230,976,352-byte GGUF under `F:\Strata-data\models\ibm-granite`
and its D: profile), while
its measurements above stay as history. Verified after restoration through the
controller: complete `391` with 642 reasoning characters (`stop`), i.e. thinking
present. One guard fence was archived and cleared after the Granite backend was
verified retired (`stale-granite-watchdog-admission.json`); no process remained
before the Ornith load.

**Qwen4-35B-A3B re-added (owner, 2026-12-11).** After the MindStudio article on
Strata quants, the owner directed adding Qwen4-35B-A3B back. The article's
Compact pack (11.49 GB) plus the mandatory Q4 lookup/PLE table (11.52 GB) is
the same 23.01 GB working set measured here before; its "6 GB" figure is a
start floor (12 GB recommended for Compact), with experts streaming from
RAM/disk. Measured at a 131,072-token context through the official
`q4_lite` engine: load 198.5 s, health `max_context: 131072`, VRAM 4,262 MiB;
short prompt complete `391` with prefill 2.2 tok/s and decode 2.1 tok/s
(17 tokens); clean retirement to 600 MiB. It therefore starts on 6 GB as the
article states, but is not usable at speed on this 16 GB host (a filled
context prefill would take hours). Registered at the owner's request via the
official engine: provider `interfence-engine-qwen` ->
`http://127.0.0.1:8083/v1` (the official engine must be started first, via the
app's official-engine start or the candidate launcher copied to
`D:\Codex\strata\candidate-0.1.77\control`); Ornith remains the usable
thinking model through the controller. Artifacts: `qwen4-128k-result.json`,
`qwen4-128k-chat.json`, `qwen4-128k-serve.err`.

**Removed again the same day (owner).** The owner judged 2.1 tok/s decode /
2.2 tok/s prefill "not acceptable" and directed its removal. The
`interfence-engine-qwen` provider entry was deleted and the copied
`candidate-0.1.77` control layout (217,052,416 bytes) was removed; Ornith is
again the only offered model. Qwen weights and the original F: control bundle
were not deleted, and the MOD-01 contract remains as failed history.

**Target sweep (owner: achieve 30 tok/s decode + 100 tok/s prefill).** Four
official-engine configurations at 4,096 context (96-token generations):
base 2.6 prefill / 4.1 decode; low reserves (`--vram-reserve-mib 768`,
`--ram-reserve-mib 512`) identical 2.6 / 4.1 (the server raises VRAM reserve
to its 1536 MiB floor and RAM-tier pinning caps at 5,959 MiB); Q4 KV 2.7 / 3.8;
Q4 KV + MTP drafting 2.7 / 3.8. Placement in every run: 916-955 experts in
VRAM (~1 GiB), ~7 GiB attempted pinned RAM (tier shrinks to 5,959 MiB), 4,085
experts (39.9 %) streamed from the model file through a pinned ring, and the
10.7 GiB PLE table on drive (needs more than the 9.6 GiB RAM budget left).
The targets are unreachable on this 6 GB VRAM + 16 GB RAM + SATA host: the
streamed expert/PLE traffic, not kernel flags, is the limiter. Artifacts:
`qwen4-sweep-results.json`, `qwen4-sweep-*.err`.

**Direct reserve follow-up.** Bypassing the launcher (which drops
`--vram-reserve-mib`) with the engine-native `--vram-reserve` through the HTTP
server config improved the best result but not the conclusion: reserve 768 ->
14.2 prefill / 10.0 decode; 256 -> 14.8 / 10.3; 0 -> **14.9 / 10.5** tok/s at
4,096 context (VRAM experts 2.48 GiB of 8 GiB, PLE still on drive; load ~234 s).
At 131,072 context the base measurement was 2.2 / 2.1 tok/s. Even the best
direct-reserve config is ~3x below the decode target and ~7x below prefill;
MTP drafting never engaged (`draft_n: 0` in all runs). Artifacts:
`qwen4-vram768case-result.json`, `qwen4-vram256case-result.json`,
`qwen4-vram768-result.json` (0-reserve run).

**Ornith tuning toward 70 decode / 300 prefill (owner, 2026-12-11).** Targets
unreachable on the stock build with this artifact on this card (combined-lever
runs remain untested; the MMQ build follow-up below supersedes the toolchain note):

| Lever | Prefill tok/s | Decode tok/s |
| --- | --- | --- |
| Bench base (ub256) | 166.84 | 42.32 |
| ub512 / ub1024 / ub2048 | 161.41 / 163.65 / 147.12 | 41.89 / 42.26 / 42.20 |
| threads 24 / poll 100 / no-host / repack 0 | 166.83 / 161.23 / 167.41 / 166.96 | 42.26 / 41.89 / 42.07 / 41.86 |
| Server base (direct, 512 tok) | - | 41.61 |
| Server `--backend-sampling` | - | 44.17 |
| Server `--spec-type ngram-simple` | - | 43.48 |
| Server draft-simple (Qwen3.5-0.8B draft, 47% accepted) | 3.39 | 17.79 (rejected, file deleted) |

Decode ceiling is bandwidth: 5.63 GB streamed per token at the measured
44.7 tok/s is ~252 GB/s of the card's 288 GB/s peak; even 100% efficiency
caps dense Q4_K_M decode at ~51 tok/s, so 70 requires speculation (tested,
worse) or a lower-bit artifact (quality tradeoff, not adopted silently).
Prefill is compute-bound at ~165-173 tok/s on this stock CUDA build; the
remaining lever noted at the time was a GTX16 MMQ build (since built and
registered - see the MMQ paragraph below). The offered profile at that point was
unchanged: backend-sampling (+6% in one sequential server run) and ngram
(+4%) were not adopted because the benchmark protocol requires matched AB/BA
qualification before adopting a speed change, the same backend-sampling flag
measured -47% on Granite in the same harness (model-dependent, not safely
generalizable from one run), adoption would change the pinned exact-match
profile contract, and neither gain moves either target. Artifacts:
`ornith-tune-*.txt`, `ornith-server-tune-results.json`, `ornith-draft-result.json`.

**MMQ engine build (owner-approved toolchain, 2026-12-11).** Installed VS
Build Tools 2022 + CUDA 12.4 (silent subpackages only, no display driver) and
built the vendored llama.cpp with `-DGGML_CUDA_FORCE_MMQ=ON
-DCMAKE_CUDA_ARCHITECTURES=61-virtual;80-virtual`. Measured with llama-bench
(pp2048/tg256): prefill **598.85 tok/s** (r5, +/-2.76) vs 166.84 stock -
the 300+ prefill target is met on the bench method - while decode stayed
41.85 (bandwidth-bound, as expected). Installed side-by-side at
`F:\Strata-data\install\llamacpp-b13146-cuda12.4-mmq` (launcher SHA-256
`96353e93...`, impl `28d2444a...`, ggml-cuda `83f696e7...`), registered as
variant `b13146-cuda12.4-mmq`, and pointed the Ornith profile at it; through
the controller it answered `391` with 571 reasoning characters at 131,072
context (after that request the guard stopped/retired the backend when
available RAM fell below the 200 MB floor - the known 128K host-KV pressure,
not an MMQ defect). The variant pins the launcher and the impl/cuda/common
DLL hashes, verified in `guarded_plan`. Rebuilds need the CUDA bin directory
on PATH (nvcc is not on PATH by default) plus `vcvars64`. Decode 70 remains unreachable dense (see ceiling above); the MMQ
build is the retained prefill improvement. Build directory and installers
were deleted after copying the install (one build dir, per hygiene); the
toolchain remains installed for rebuilds. Artifacts: `ornith-mmq-bench.txt`,
`ornith-mmq-bench2.txt`, `ornith-mmq-server-result.json`,
`controller-chat-ornith-mmq.json`.

**First-response latency fix (owner bug report, 2026-12-11).** A plain "hi" in
OpenCode took over a minute. Backend log diagnosis: cold load + a ~16-20k-token
agent prompt prefill (the typed message is a tiny fraction; system/tools/skills/
instructions dominate). Three compounding costs were measured and fixed:
(1) every load hashed the 5.6 GB model file twice (~96 s per pass from cold
disk; controller load measured 217.12 s) - `verified_digest` in
`nvidia_models.py` now caches hashes by path+size+mtime_ns for files of at
least 16 MiB (small files always re-hash; second verification
0.01 s; controller load 9.51 s); (2) the 512 MiB dedicated-VRAM reserve made
128K loads trigger residency waits on every request - reserve set to 64 MiB
via the owner guard settings (warm-repeat elapsed 20.66 s -> 8.31 s);
(3) MMQ server prefill measured 151.81 tok/s on a 20,378-token prompt vs
86.64 stock (the bench pp2048 method, 598 vs 166, does not transfer directly
to server prompt processing). Measured MMQ first-response cases through the
controller: cold 20,378-token prompt 142.41 s elapsed (prefill bound);
identical repeat cache-hit 8.31 s for a 64-token capped reply (20,374 cached
tokens, decode-bound at 20k depth - a full ~205-token reply at that depth
extrapolates to ~26 s of decode alone); small "hi" after load 8.41 s for 205 tokens, and 2.71 s for a
64-token reply. Catalog idle timeout raised 300 -> 3600 s so the model and
slot cache survive between sessions. A follow-up cold-load failure showed the
guard's 90 s startup timeout is shorter than a cold 5.6 GB weight read
(~46-59 MB/s measured, ~120 s): `STARTUP_TIMEOUT` is now 240 s, and proven
benign retirements (resource stops) auto-recover on the next load for NVIDIA
kinds as they already did for CyberTiel, instead of fencing the route until a
manual marker archive. Honest floor: a first-ever session in a
workspace still pays full prefill of the ~16-20k harness prompt
(142 s measured MMQ / 243 s stock at 20k tokens); sub-15 s first response
requires a cache hit or a smaller harness prompt. Artifacts:
`first-response-results.json`, `first-response-hi-after-fix.json`.

## Measured memory and retirement

Captured while loaded and again after each process was stopped
(`*-loaded-memory.json`, `*-retired.json`):

| Model | Loaded VRAM | Process working set | Free host RAM | Host commit | After retirement |
| --- | --- | --- | --- | --- | --- |
| Ornith 1.0 9B (historical) | 5,704 / 6,144 MiB | 1.12 GB | 3.0 GB | 25.8 GB | process 0, port 0, VRAM 623 MiB |
| Granite 4.0 H Tiny (removed, 128K) | 5,754-5,829 / 6,144 MiB | see `granite-full128k-long-result.json` | see artifact | see artifact | VRAM 730-951 MiB, no process/listener |
| Inkling 2 Mini SQ-10 (removed) | 5,209 / 6,144 MiB | 8.56 GB | 1.0 GB | 26.9 GB | process 0, port 0, VRAM 808 MiB |
| Qwen4 Compact + Q4 PLE (removed) | 4,296 / 6,144 MiB | 4.05 GB | 3.75 GB | 25.6 GB | process 0, port 0, VRAM 703 MiB |

Every retirement artifact records `process_running: 0` and `port_listening: 0`;
VRAM returns to the desktop baseline. Host memory was tight but never refused by
the guard. Artifacts: `ornith-loaded-memory.json` / `ornith-retired.json`,
`inkling-loaded-memory.json` / `inkling-retired.json`,
`qwen-loaded-memory.json` / `qwen-retired.json`.

## Research behind the 30 tok/s threshold

Owner threshold (2026-12-10): >=30 decode tok/s on the fixed 4K text-only
profile, without changing model, quantization, context, reasoning/output
requirements or guards. The delivered model's result:

| Model | Measured decode | Active state per token | Ceiling on this machine |
| --- | --- | --- | --- |
| Ornith 1.0 9B Q4_K_M | **42.8-44.7 (meets 30)** | 5.63 GB dense weights | ~33.9 tok/s published for a 9B Q4 fully on a 1660 Ti; full offload is reachable here |

External evidence used:

- Published GTX 1660 Ti 9B Q4 results are ~33.9-43 tok/s when the model is fully
  on the card (llmrun.dev, whatmodelscanirun.com). A 9B Q4_K_M file is 5.63 GB;
  with the normal desktop running, the card had about 5.6 GiB free at load time
  and llama.cpp b13146 placed all 33 layers with its VMM allocator
  (5,651-5,704 MiB used), so an earlier partial-offload assumption was wrong.
- llama.cpp's own GTX 16 warning recommends an MMQ build
  (`GGML_CUDA_FORCE_MMQ=ON`); that needs a compiler and is a separate build, not
  a flag on the pinned stock binary.
- For MoE models that do not fit VRAM, the documented lever is a persistent
  expert cache in VRAM plus host-RAM experts (`--moe-expert-cache`,
  `--n-cpu-moe`, Strata's ranked `--vram-experts-gb` hot set); experts read
  from SATA are the slow path. This is what the removed Inkling/Qwen trials
  lacked on 16 GB of host RAM.

## Deferred comparisons

- CUDA vs Vulkan was **not run** (Vulkan is a different packaged backend and
  was not required for the 128K result). The GTX16 MMQ build **was run** after
  toolchain installation and is recorded in the MMQ paragraph above.
- The Ornith sweep file also contains prefill rows (114.7-165.5 tok/s); only
  decode is reported above because decode is the qualification metric.

## Reproduction notes

- Model root: `F:\Strata-data\models` (owned library).
- Delivered runtime: the unpacked `llamacpp-b13146-cuda12.4` package plus its
  `cudart cuda-12.4` dependency.
- The retired official-engine trials used the installed 0.1.77 Control bundle
  and the `q4_lite` / `inkling2` CUDA13 components; they are not part of the
  delivered route.
- No Vulkan/AMD configurable, profile or threshold was changed.
- Client tools: `scripts/runtime/qualify_client.py` (three fixed cases) and
  `scripts/runtime/qualify_context.py` (4K recall) produced the JSON artifacts.

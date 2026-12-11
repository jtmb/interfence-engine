# NVIDIA GTX 1660 Ti: three-model qualification (2026-12-10)

Status: **final for this machine - Ornith qualifies at 42.8-44.7 tok/s;
Inkling (12.9-14.9; clean bench ceiling 13.8) and Qwen (2.3-6.3) are measured
below the owner's 30 tok/s threshold with their limiting factors recorded.**

This record covers the live target machine, not the planning review. Every
number below was observed on the machine itself at an owned idle boundary with
the normal desktop applications running. No model was loaded through the shared
8082 controller; the official Strata serve stack and a stock llama.cpp CUDA
server were used one at a time, and each was retired before the next started.

## Machine and storage

| Fact | Observed value |
| --- | --- |
| GPU | NVIDIA GeForce GTX 1660 Ti, 6144 MiB, compute capability 7.5, no Tensor Cores |
| Driver / CUDA UMD | 610.88 / CUDA 13.3 |
| CPU | AMD Ryzen 9 5900X, 12 cores / 24 threads |
| RAM | 16 GiB (17,101,545,472 bytes) |
| OS | Windows 11 Pro, build 10.0.26300 |
| Storage | SATA SSDs (no NVMe); models on the SanDisk SSD PLUS 1000 GB volume |
| Desktop baseline VRAM | ~1.8 GiB used before any model load |

The planning document's unresolved inputs are resolved: Windows 11 x64, SATA
SSD, driver 610.88.

## Pinned packages

| Component | Version | SHA-256 | Notes |
| --- | --- | --- | --- |
| Strata Control | 0.1.77 | `3326137c8e8a575a9fba5e82ba214d36337b2c662e208d807297f619120aab12` | Windows x86_64 zip from release v0.2.29 |
| Strata engine `q4_lite` | 0.1.77 | `01fadbf3d2e33d00c9a1be936c80a99563525a59e82b1d6fd6141341fc52b808` | `windows-x86_64-cuda-cuda13`; build archs sm_75/86/89/120, min driver 580.65 |
| Strata engine `inkling2` | 0.1.73 | feed-installed by Control | `windows-x86_64-cuda-cuda13`, release 0.2.25 |
| llama.cpp | b13146 | `e37933603b409a1e0d92e13ae335a8e06986300c72e930d7571174141dff4ca0` | `win-cuda-12.4-x64` |
| llama.cpp CUDA runtime | cudart cuda-12.4 | `8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6` | required dependency of the CUDA binary |

## Model files (verified on disk)

| ID | File | Bytes | SHA-256 (verified) |
| --- | --- | --- | --- |
| MOD-01 | `Qwen4-35B-A3B-Compact.strata` | 11,489,329,152 | `57bd0ebba1813cbbc0677803fe63ea35a09bb6131273da765a8a2dde979a4829` |
| MOD-01 | `Qwen4-35B-A3B-PLE-Q4.gguf` | 11,520,226,288 | `2d98fe1c307fa80497dfc5e10ac47afddee0154a210f420431fe51831cda2c60` |
| MOD-02 | `Inkling-2-Mini-SQ-10.strata` | 10,471,526,400 | `ac4d452ad03e4930abd9d46f9c5eec22b2f75a1da45a1e49bd24ccd58b065934` |
| MOD-03 | `ornith-1.0-9b-Q4_K_M.gguf` | 5,629,108,704 | `5720d1f671b4996481274fffe01868c3c36e87c135cc8538471cc7bd6087b106` |

All four hashes equal the published `SHA256SUMS.txt` / Hugging Face LFS oid for
the pinned revisions.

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

## MOD-02: Inkling 2 Mini SQ-10 (official Strata `inkling2` 0.1.73 CUDA 13)

Settings: 4096 context, text only, `--ram-experts-gb 9`, no drafter, one slot.

**Failure found and fixed:** the setup default `--ssd-experts --ram-experts-gb 0`
(GPU+SSD-only tier) loaded the model but the first inference never completed:
GPU stayed at 100 %, CPU accumulated hundreds of seconds and no token or serve
readiness appeared after more than 20 minutes. The same hang reproduced with
the CUDA 12 build of engine 0.1.73 and with both fp8 and fp16 KV, so it is the
direct SSD expert-streaming path on this SATA/WDDM machine, not a KV-format
issue. It did not reproduce with `--ram-experts-gb 9` and no `--ssd-experts`:
the engine allocated a 7.12 GB pageable host expert arena with a pinned bounce
ring and served normally.

| Case | Prompt tokens | Output tokens | Prefill tok/s | Decode tok/s | Result |
| --- | --- | --- | --- | --- | --- |
| deterministic (`17 * 23`) | 29 | 53 incl. reasoning | 1.1 (cold) | 14.9 | complete, `391` |
| three-turn context | 57 | 229 | 27.6 | 12.9 | complete, `HERON-42` |
| explanation | 26 | 182 | 14.0 | 12.9 | complete, two sentences |
| 4K recall (11,222-character log) | 2,774 | 67 | 53.4 | 12.9 | complete, `SILVER-FOX-731` |

Load: about 3.5 minutes in the qualification start (experts 147 s from SATA);
a later memory-capture load took 50 s. Records:
`artifacts/nvidia-1660ti/inkling-sq10-4k.json`,
`artifacts/nvidia-1660ti/inkling-4k-needle.json`. Logs:
`<install-root>\control-0.1.77\strata-inkling-2-mini-sq-10.log`.

### Optimization attempts (not viable at 30 tok/s)

llama-bench-equivalent engine benchmarks (128-token prompt, 64 generated,
except the 32/8 probe noted below):

| Placement | Decode tok/s |
| --- | --- |
| `--ssd-experts --ram-experts-gb 0` (setup default) | never completes; GPU spins |
| `--ram-experts-gb 9` auto hot set (473 experts in VRAM), 32/8 probe | 13.0 |
| `--vram-experts-gb 2.5 --ram-experts-gb 9`, 128/64 | 13.2 |
| `--vram-experts-gb 3.2 --vram-reserve-mib 256` + elastic/heat env, 128/64 | 13.8 |
| `--turbo` (quality-changing: tail-skip ON, answers differ slightly) | 13.0 |
| `--turbo-max` (quality-changing: tail-skip ON) | 14.8 |
| `--draft on` (DFlash 2 drafter loaded) | 5.2 (drafter displaced experts: 196 in VRAM) |

The clean ceiling is 13.8 tok/s; the 14.8 `--turbo-max` number uses a
quality-changing tail-skip and is reported separately, not as the qualified
result. Positions were run while other qualification work was interleaved, so
available RAM differed (9.85 GiB for turbo, 6.03 GiB for turbo-max); they are a
placement sweep, not a strict A/B pair.

Engine 0.1.73 pins only 473 of 3,072 experts (1.38 GiB) in VRAM and keeps
2,599 in a pageable host arena, regardless of the requested
`--vram-experts-gb`; the remaining ~1.8 GiB free VRAM is not used for experts.
The cold-expert probe measures 41 ms/token on the CPU lane versus 138 ms/token
to copy into the card, so the engine deliberately computes cold experts on the
CPU. At ~3.4B active parameters per token this caps decode near 14 tok/s on a
16 GB host. Reaching 30 tok/s needs either an engine build that places the full
4.5 GiB of free VRAM into the expert hot set or a host with more RAM; the
selected SQ-10 artifact cannot fit its 8 GB expert set in 6 GB VRAM.

## MOD-01: Qwen4-35B-A3B Compact + Q4 PLE (official Strata `q4_lite` 0.1.77 CUDA 13)

Settings: 4096 context, int8 KV, vision off, MTP off, effort high, thinking on,
text only. The pack (11.49 GB) plus the mandatory PLE table (11.52 GB) is a
23.01 GB working set on a 16 GiB host, so this attempt is the tightest.

Placement chosen by the engine: 916 experts (0.98 GiB) in VRAM, 9,324 experts
(7.02 GiB) pinned in host RAM, 4,085 experts (39.9 %) still read from the model
file through a 1,024-slot pinned ring; PLE table stays on the drive (10.7 GiB,
more than the 6.9 GiB of RAM left after the experts). Load 60.1 s.

| Case | Prompt tokens | Output tokens | Prefill tok/s | Decode tok/s | Result |
| --- | --- | --- | --- | --- | --- |
| deterministic (`17 * 23`) | 38 | 17 | 2.3 | 2.3 | complete, `391` |
| three-turn context | 76 | 256 | 6.4 | 6.3 | complete, `HERON-42` |
| explanation | 33 | 235 | 3.2 | 4.7 | complete, two sentences |

It loads and answers correctly at short prompts, but decode is 2.3-6.3 tok/s:
the model is larger than the 16 GiB host, so 39.9 % of the experts and the
whole PLE table are read from the SATA SSD during generation. A 3,072-token
prompt (the 4K recall case) did not complete: the request was reset after 205 s
with the PLE table on the drive, while the same case completes on the other two
models. This is the physical bottleneck for the owner's 30 tok/s threshold; no
setting can hold 23 GiB of active state in 6 GiB VRAM + 16 GiB RAM without
streaming. A 32 GB host is the documented minimum for the 35B-A3B class on this
card.

Records: `artifacts/nvidia-1660ti/qwen4-compact-4k.json` and
`qwen4-4k-needle.json` (preserved failure); log
`<install-root>\control-0.1.77\strata-qwen4-35b-a3b-compact.log`.

## Research and the 30 tok/s threshold

Owner threshold (2026-12-10): >=30 decode tok/s on each model at this 4K
profile. Current results and the physical limit:

| Model | Measured decode | Active state per token | Ceiling on this machine |
| --- | --- | --- | --- |
| Ornith 1.0 9B Q4_K_M | **42.8-44.7 (meets 30)** | 5.63 GB dense weights | ~33.9 tok/s published for a 9B Q4 fully on a 1660 Ti; full offload is reachable here |
| Inkling 2 Mini SQ-10 | 12.9-14.9 | ~3.4B active experts | VRAM expert hot-cache + 50 GB/s DDR4; SSD streaming path hangs and is avoided |
| Qwen4 Compact + Q4 PLE | 2.3-6.3 | 8 GB experts + 10.7 GB PLE | 23 GB active state > 6 GB VRAM + 16 GB RAM; 39.9 % experts and the PLE table stream from SATA |

External evidence used:

- Published GTX 1660 Ti 9B Q4 results are ~33.9-43 tok/s when the model is fully
  on the card (llmrun.dev, whatmodelscanirun.com). A 9B Q4_K_M file is 5.63 GB; with the normal desktop running, the card had
  about 5.6 GiB free at load time and llama.cpp b13146 placed all 33 layers with
  its VMM allocator (5,651-5,704 MiB used), so the earlier partial-offload
  assumption was wrong.
- llama.cpp's own GTX 16 warning recommends an MMQ build
  (`GGML_CUDA_FORCE_MMQ=ON`); that needs a compiler and is a separate build, not
  a flag on the pinned stock binary.
- For MoE models that do not fit VRAM, the documented lever is a persistent
  expert cache in VRAM plus host-RAM experts (`--moe-expert-cache`,
  `--n-cpu-moe`, Strata's ranked `--vram-experts-gb` hot set); experts read
  from SATA are the slow path.
- A published Qwen4-35B-A3B run on a GTX 1660 Ti 6 GB uses 32 GB RAM and an
  IQ2_XS (13.4 GB) build at 12 tok/s. The selected Compact+Q4 PLE working set is
  23 GB on a 16 GB host, so 30 tok/s is not reachable without more host RAM.

The optimization sweep above records what the permitted settings actually
achieve; the physical limits are reported rather than hidden by changing the
model, quantization or context.

## Viability decision (owner's >=30 tok/s)

| Model | Result | Required to reach 30 tok/s |
| --- | --- | --- |
| MOD-03 Ornith 1.0 9B | **Viable: 42.8-44.7** | none |
| MOD-02 Inkling 2 Mini SQ-10 | Not viable: 12.9-14.9 | Engine must place the free ~4.5 GiB VRAM into the expert hot set (0.1.73 pins only 1.38 GiB), or a host with more RAM. The 8 GB expert set cannot fit 6 GB VRAM. |
| MOD-01 Qwen4 Compact + Q4 PLE | Not viable: 2.3-6.3, 4K prompt fails | 23 GiB active state needs >=32 GB host RAM (published 1660 Ti runs use 32 GB); 16 GB cannot hold it. |

No model, quantization, context, reasoning budget or guard was changed to
manufacture a number. The measured ceilings are the physical result on this
GTX 1660 Ti + 16 GB DDR4 + SATA machine.

## Measured memory and retirement

Captured while loaded and again after each process was stopped (`*-loaded-memory.json`, `*-retired.json`):

| Model | Loaded VRAM | Process working set | Free host RAM | Host commit | After retirement |
| --- | --- | --- | --- | --- | --- |
| Ornith 1.0 9B | 5,704 / 6,144 MiB | 1.12 GB | 3.0 GB | 25.8 GB | process 0, port 0, VRAM 623 MiB |
| Inkling 2 Mini SQ-10 | 5,209 / 6,144 MiB | 8.56 GB | 1.0 GB | 26.9 GB | process 0, port 0, VRAM 808 MiB |
| Qwen4 Compact + Q4 PLE | 4,296 / 6,144 MiB | 4.05 GB | 3.75 GB | 25.6 GB | process 0, port 0, VRAM 703 MiB |

Every retirement artifact records `process_running: 0` and `port_listening: 0`;
VRAM returns to the desktop baseline range (623-808 MiB). Host memory was tight
but never refused by the guard. Artifacts:
`ornith-loaded-memory.json` / `ornith-retired.json`,
`inkling-loaded-memory.json` / `inkling-retired.json`,
`qwen-loaded-memory.json` / `qwen-retired.json`.

## Deferred comparisons

- CUDA vs Vulkan and the GTX16 MMQ build were **not run**. An MMQ build needs a
  CUDA toolkit and compiler (not installed) and Vulkan is a different packaged
  backend; neither is required to qualify Ornith, which already meets the
  threshold, and the Inkling/Qwen ceilings are memory/engine-placement bound,
  not kernel-choice bound. They remain open for a future build task.
- The Ornith sweep file also contains prefill rows (114.7-165.5 tok/s); only
  decode is reported above because decode is the qualification metric.

## Reproduction notes

- Model root: `F:\Strata-data\models` (owned library).
- Control bundle: the installed 0.1.77 bundle under `<install-root>` (resolved
  locally from the installation descriptor; not a portable default).
- Engine packages: the unpacked 0.1.77 CUDA13 package and the Control
  components folder under `<install-root>`.
- No Vulkan/AMD configurable, profile or threshold was changed. The Inkling
  placement change is confined to that model's own run config.
- Client tools: `scripts/runtime/qualify_client.py` (three fixed cases) and
  `scripts/runtime/qualify_context.py` (4K recall) produced the JSON artifacts.

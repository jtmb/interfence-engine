# Qwen4-35B-A3B installed, runtimes brought current - 2026-12-06

Owner request: install the newly released Qwen4 35B A3B at Q6 "with the same
settings that were used for cybertiel", and make sure both runtimes (Strata and
llama.cpp) are current so the new model does not hit speed or compatibility
problems.

## Q6 is not published and would not fit

`ggml-org/Qwen4-35B-A3B-GGUF` publishes Q2_K (27.9 GB), Q4_K_M (32.9 GB) and
Q8_0 (49.0 GB). A Q6 of this model is about 51 GB; this machine has 20 GB of
VRAM (RX 7900 XT) and 32 GB of RAM. The owner chose **Q4_K_M with a fitted
split** when asked, and that is what is installed.

## Weights

`F:\Strata-data\models\ggml-org\Qwen4-35B-A3B-GGUF`, every file hash-verified
against the published LFS digest (`acquisition.json` in the same folder):

| file | bytes | sha256 |
| --- | ---: | --- |
| `Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf` | 10,948,032 | `3541f3a4...8e972c` |
| `Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf` | 27,989,660,224 | `5adee87d...1a0634` |
| `Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf` | 4,897,230,240 | `70d8ede7...5f5e7` |
| `mtp-Qwen4-35B-A3B-Q8_0.gguf` | 2,006,806,176 | `665a2bdf...ab0e4` |
| `mmproj-Qwen4-35B-A3B-Q8_0.gguf` | 614,194,208 | `a9a7a9f7...cc491` |

Shard 1 is metadata only (`general.architecture=qwen4exp`, 40 blocks, 256
experts, 1,048,576-token native context, hybrid SSM/attention). The MTP sidecar
carries `blk.40.nextn.*` (32 tensors). The vision projector is downloaded but
not loaded; the model is text-only here.

## Engine

Official llama.cpp **b13024** (Windows Vulkan x64, published 2026-12-06, sha256
`7eca536a...f591f`), installed side by side at
`D:\Codex\strata\backend-updates\llamacpp\b13024-vulkan`. `llama-server
--version` reports build 13024 (commit 2ed8d0971); the binary exports
`llama_model_qwen4exp` and its MTP graph, which is the architecture the GGUF
declares. The b12177 engines CyberTiel and Ornith use are untouched.

## Settings

CyberTiel's context, cache, sampling, thinking and guards are kept; the
placement and two loading flags are fitted to this model, and speculative
decoding is off. Each deviation is measured below.

- 131072 context, Q8_0 K and V, `--parallel 1`, Vulkan0, flash attention on,
  batch 1024 / ubatch 256, threads 12, the same sampler values,
  `--no-context-shift`, `--fit off`, backend sampling.
- `--n-gpu-layers 99` plus CyberTiel's own placement pattern,
  `--override-tensor`: the 10.7 GiB per-layer-embedding (PLE) n-gram table and the
  **gate/up** expert tensors of blocks 0-14 stay on the CPU; the down
  projections and everything else stay on the GPU. Copying CyberTiel's pattern did
  not improve decode on its own (24.6 → 22.6 tok/s with MTP on), so placement was
  not the cause of the slow figure. It did raise the prompt graph from 22 to 32
  splits; the token graph already ran at 2 splits with `--n-cpu-moe`.
- `--load-mode none --lazy-mode off`: the PLE table stays resident instead of
  being re-read from disk per token. This is the single biggest speed decision.
- `--spec-type none`. **The Qwen4 MTP head is a separate 1.9 GiB sidecar GGUF**,
  unlike CyberTiel's integrated NextN block. Three draft passes per step cost
  more than the drafts save: the identical placement measured 22.6 tok/s with
  MTP-3 and 48.8 tok/s without it. The sidecar is still hash-pinned on disk so
  the decision can be revisited if llama.cpp makes drafting cheaper.
- `--cache-ram 0 --ctx-checkpoints 0`, and the saved interactive guards
  (200 MB RAM/commit floors) are applied by the controller.

Profile `D:\Codex\strata\profiles\qwen4-gpu-sampling-cpu15gu-u256-b13024-vulkan-q4_k_m-interactive.json`
(sha256 `4fbb5a3b3d3343de422752ea2904e3c6040c64b2babfb23ea4954fc81e98c383`),
catalog id `qwen4-35b-a3b-q4_k_m-llamacpp-b13024-vulkan`, OpenCode model
`strata/qwen4`.

## Measured

One short code request per configuration (43 prompt tokens, 90-205 generated)
unless stated; no oracle and no matched pair. Observations, not an accepted
rate.

| configuration | prefill | decode | note |
| --- | ---: | ---: | --- |
| mmap, lazy auto (model-card default) | 8.8 tok/s | 17.2 tok/s | PLE re-read from disk per token |
| mmap, lazy off | 18.8 tok/s | 20.7 tok/s | page cache still evicted |
| resident PLE, `--n-cpu-moe 10`, MTP-3 | 185.4 tok/s | 24.6 tok/s | first attempt |
| resident PLE, override-tensor 15 blocks, MTP-3 | 157.7 tok/s | 22.6 tok/s | decode unchanged; placement was not the cause |
| **resident PLE, override-tensor 15 blocks, no MTP** | **260.4 tok/s** | **48.8 tok/s** | **installed** |
| same, override-tensor 12 blocks | 252.6 tok/s | 47.4 tok/s | no gain, less headroom |
| same, 15 blocks, `--no-repack` | 84.0 tok/s | 50.8 tok/s | prefill collapse, rejected |
| installed profile through the controller, 22,639-token OpenCode prompt | 580 tok/s | 38.4 tok/s | realistic long-context rate |

Load time 24-28 s; GPU model buffer 15,541 MiB plus 1.7 GiB KV; CPU model
buffer 11,501 MiB (10,987 MiB of it the PLE table) plus 4,320 MiB of repacked
expert tensors.

For comparison on the same machine: the managed CyberTiel run of 2026-12-06
02:55 measured 30.69 tok/s decode over 422 and 366 tokens with 40.9 % and
39.7 % draft acceptance (`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\2026-12-06_025559_129747_managed-cybertiel-UD-Q4_K_XL\stderr.log`
lines 678, 682, 714 and 718), and its fast-recipe probe recorded 57-60 tok/s on
short prompts with much higher acceptance. Qwen4's 48.8 on a short prompt and 38.4 on
a 22k context are between those two CyberTiel figures.

## Memory limit found and handled

The model needs about 15.5 GiB of system RAM (10.7 GiB PLE + 4.2 GiB repacked
experts + the rest) on top of ~17.0 GiB of VRAM (15,541 MiB of weights plus
1,700 MiB of KV and 166 MiB of compute buffers). With Discord, Spotify, OpenCode
and the browser already running, one OpenCode request drove available RAM to
172 MB and the interactive guard stopped the model cleanly (report:
`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\2026-12-06_040617_793551_managed-qwen4-Q4_K_M\result.json`,
`status stopped`, `reason physical RAM admission/early-stop limit`, retired).
The guard was not weakened. Trimming idle working sets (`EmptyWorkingSet`, 2.5
GiB reclaimed, nothing closed) restored 5.4 GiB free after load, and the next
OpenCode request completed.

This is the machine's real limit: Q4_K_M fits with roughly 5 GiB to spare only
when idle apps are trimmed. A Q2_K build would need about 4 GiB less, at lower
quality.

## Verified through the controller and OpenCode

- Controller on the updated Strata control bundle (0.1.75.2) loaded the model:
  health reports `loaded: true`, `max_context: 131072`.
- `opencode-cli run -m strata/qwen4 "Reply with exactly: qwen4-open ok"` ->
  `qwen4-open ok`.
- `opencode-cli run -m strata/qwen4 "Use the read tool to read line 1 of
  HANDOFF.md..."` -> called the `read` tool and returned
  `# Current handoff  -  interfence-engine (standalone)`.
- After the no-MTP profile replaced the first one, the same controller loaded it
  and a code request decoded at 38.4 tok/s over a 22,639-token OpenCode prompt
  (engine log `2026-12-06_044006_713698_managed-qwen4-Q4_K_M`).

## Runtime changes (repo and deployed)

- New `scripts/runtime/qwen4_runtime.py`: pins the engine bundle, all five
  artifacts, the exact argv, context/KV and the MTP header; rejects an unknown
  selection or a changed file.
- `guarded_qwen_backend.py` and `qwen36_allocation_guard.py` dispatch the new
  `qwen4-35b-a3b-v1` guard kind.
- **Revision note.** The Qwen4 dispatch was applied to the *deployed* copies in
  `D:\Codex\strata\runtime\cybertiel-native-allocation-d-2026-12-05` and to the
  repository source separately, because the two are not the same revision: the
  repository source additionally carries the load-time expert-placement work
  (`placement_fit` / `placement_policy`, `GuardedQwen.fit_expert_placement`) that
  is not deployed. The deployed revision is the one pinned by
  `controller-source.json` (27 files) and the one that ran. A future deploy from
  the repository source would also ship that unreleased placement work.
- Catalog `D:\Codex\strata\models.json` gained the entry (backup
  `models.json.before-qwen4-20261206`); OpenCode gained `strata/qwen4`.
- `scripts/runtime/model_controller.py` still names `candidate-0.1.52/control`
  in its own resolution while the launchers and the app use 0.1.75.2; the
  interpreter is byte-identical, so this is cosmetic and left alone.

## Limits

- One machine, one GPU, one probe per configuration.
- Long-context behaviour and the vision projector are untested.
- The speed is not a benchmark acceptance; it is what this hardware did on
  short requests.

## Retired (2026-12-06)

The owner removed this model: the official Strata engine now serves Qwen4 at
about three times the speed, so the llama.cpp path is gone. The catalog entry,
the profile and the 33.12 GiB of weights were deleted; `strata/qwen4` was
removed from OpenCode and the tracked deployment snapshot re-captured to
`status: match`. Receipt:
`D:\Codex\strata\evidence\2026-12-06-model-retirement-qwen4-llamacpp.json`.
The measurements above are kept as the record of what the llama.cpp path did.

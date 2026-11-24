# CyberTiel performance research handoff - 2026-11-12

> Updated 2026-11-13: the regression root cause was the 2022 AMD driver. The
> installed identity is now `cpu16-u256-mtp3-t10-cache-v1`; see
> `docs/operations/2026-11-13-70tps-driver-recovery.md` for current numbers.

## Read this first

Repository: `github.com/jtmb/veyra-monorepo` (private).

You have **repository access only**, through a cloud computer. You cannot read
`D:\` or `F:`, run the model, build the engine, or query the live host. This
document and the files under `evidence/` are the complete input for your work.

Your job is **research and design**, not execution: inspect the repository,
reconstruct the performance story from the evidence, and produce **one complete,
ordered, one-shot implementation plan** that a separate executor can apply later.

Do not ask for host access. Do not propose "run this and see" as the plan. Every
claim must be traceable to a file in this repository or to a measurement in
`measurements.json` / `evidence/`.

## 1. Executive summary

Prompt caching works and must be preserved:

- 8K prompt: **30.3 s cold -> 0.150 s warm**.
- 15K prompt: **76.578 s cold -> 0.157 s warm**.
- UI suite `prompt-cache-v1`: **2/2 samples, accuracy 1.0**.

Decode and prefill regressed about **3x** versus the accepted 2026-11-08 run:

| Metric | Accepted 2026-11-08 | Current 2026-11-12 |
| --- | ---: | ---: |
| Prefill | **772.32 tok/s** | 157-358 tok/s |
| Decode | **73.77 tok/s** | 20-25 tok/s |
| Draft acceptance | 72.995% | 57.3-65.1% |
| Prompt | 8,538 | 3,870-12,798 |
| Generated | 5,215 | 128-861 |

The current cache-off/CPU16 argv is **identical** to the accepted run except for
model paths. The engine `llama.dll` matches its build receipt, and the model
SHA256 matches. Cache flags and CPU17 were ruled out by A/B tests. The leading
hypothesis is host state (WSL/memory/scheduler), but it is **not proven**. This is
the central research question.

## 2. System context

- CPU: AMD Ryzen 9 5900X, 12 cores / 24 threads.
- RAM: 31.9 GiB.
- GPU: AMD Radeon RX 7900 XT, 21,458,059,264 B VRAM, driver 31.0.14000.58004.
- Windows power plan: Balanced; CPU performance under decode 118.9% of nominal.
- GPU power during decode: up to 297 W; GPU utilization 83% average, 100% max.
- WSL2: 12 GB memory limit, 24 vCPUs, no passwordless sudo for cache reclaim.
- Model: Cyber-Tiel-Coder-35B-A3B-MTP-UD-Q4_K_XL.gguf,
  SHA256 `0bbcf3cc9be4c976bad20e641baf629dad9c178d39ebdc9cd72129179943c06a`.
- Engine: `expert-stream-pageable-build/runtime/llama-server.exe`;
  `llama.dll` SHA256
  `357453828921aadbd3cded643e07c242c582408f550a5522df30d55fc5a6ab1f`,
  matching the retained build receipt.
- Context 131072, KV q8_0/q8_0, MTP draft `--spec-draft-n-max 2`, draft ubatch 32.
- Threads 16, batch threads 12, ubatch/batch 512, load mode `none` (private
  allocation, not the interactive mmap adapter).

## 3. Repository map

| Path | Purpose |
| --- | --- |
| `libs/strata-workbench/native/llama.cpp/` | Runtime engine source tree (expert-stream, coherent, buildable) |
| `libs/strata-workbench/native/workspace/` | Workspace/telemetry build tree (superset, research) |
| `libs/strata-workbench/scripts/runtime/` | Controller, model identities, guards, benchmark service |
| `libs/strata-workbench/scripts/checks/` | CPU-only tests and fixtures |
| `libs/strata-workbench/deploy/` | Hash-pinned runtime/profile/catalog snapshot + restore tooling |
| `libs/strata-workbench/docs/operations/` | Prior prompt-cache, recovery, cleanup records |
| `libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/` | This handoff and evidence |

Key code entry points:

- `scripts/runtime/cybertiel_model.py`: managed identities and argv. Identities at
  lines 37-42; `managed_candidate_plan` at line 438; cache flags at 446-449;
  CPU17 override at 454-457.
- `scripts/runtime/guarded_qwen_backend.py`: load guards; interactive allocation
  adapter at line 200; shared-GPU policy at lines 68, 168, 247-260.
- `scripts/runtime/interactive_guard_settings.py`: shared-GPU thresholds at
  lines 18-20 (256 MiB hard growth, 128 MiB sustained over 0.5 s).
- `scripts/runtime/benchmark_service.py`: per-suite `cache_prompt` at line 309;
  C: free-space admission at lines 313-314.
- `scripts/runtime/benchmark_registry.py`: protocol mapping at lines 51 and 71.
- `scripts/runtime/model_controller.py`: raw request proxy at line 596.
- `native/llama.cpp/tools/server/server-context.cpp`: cache init 1594-1610;
  save/load update 1881-1898; prefix reuse 4103; checkpoints 2720-2790 and
  4391-4415.
- `native/llama.cpp/tools/server/server-task.cpp`: cache alloc 1756, load 1838,
  update 1915.
- `native/llama.cpp/tools/server/server-task.h`: `cache_prompt` default at line
  78; cache state at 717-751.
- `native/llama.cpp/common/arg.cpp`: `--ctx-checkpoints` 1709, `--cache-ram`
  1727, `--cache-idle-slots` 1744.

## 4. Current installed configuration

| Setting | Value |
| --- | --- |
| Identity | `cpu16-u256-mtp3-t10-cache-v1` |
| Profile | `deploy/profiles/cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-v1.json` |
| Profile SHA256 | `cf01631f246b036192bc5be6af8817685d9ed783d40da3cbb5253c3f95b21ad3` |
| CPU gate/up layers | 16 (blocks 0-15) |
| Ubatch / batch | 256 / 512 |
| Load mode | `none` |
| `--cache-ram` | 4096 MiB |
| `--ctx-checkpoints` | 8 |
| `--checkpoint-min-step` | not set (default 8192) |
| Threads / batch threads | 10 / 10 |
| MTP | `--spec-draft-n-max 3`, `--spec-draft-n-ubatch 32` |
| CPU model buffer | 5187.31 MiB |
| Vulkan model buffer | about 16.5 GiB |

Other identities in `cybertiel_model.py` matter for A/B design:

- `cpu16-mtp2-cpuvision-v1`: accepted 2026-11-08 winner, cache 0/checkpoints 0,
  CPU16, ubatch512.
- `cpu16-mtp2-cpuvision-cache-v1`: CPU16, cache 4096/checkpoints 8.
- `cpu16-mtp2-cpuvision-cache-none-v1`: CPU17, cache 4096/checkpoints 8 (current).
- `cpu16-mtp2-cpuvision-cache-none-nockpt-v1`: CPU17, cache 4096/checkpoints 0.
- `cpu16-mtp2-cpuvision-cache-off-v1`: CPU16, cache 0/checkpoints 0 (exact
  accepted argv except paths).
- `cpu16-u256-mtp3-t10-cache-v1`: current; CPU16, ubatch256, threads10, MTP3,
  cache4096/checkpoints8; measured 73.57 tok/s decode and 24.347 s -> 0.073 s at
  15K after the 2026-11-13 GPU-driver fix.

## 5. Measurements

All values are in `measurements.json`; raw sources are in `evidence/`.

### Manual, cache-on, CPU17

| Prompt | TTFT | Prefill | Decode | Output |
| ---: | ---: | ---: | ---: | ---: |
| 12,798 cold | 59.726 s | 214.3 | 19.95 | 128 |
| 12,798 repeat | **0.137 s** | 29.2 (4 new) | 20.19 | 128 |
| 3,870 | 10.794 s | 358.5 | 23.59 | 128 |
| 8,070 | 23.496 s | 200.5 | 25.13 | 128 |
| 12,270 | 29.980 s | 157.2 | 21.15 | 128 |

### Manual, cache-off, CPU16

| Prompt | TTFT | Prefill | Decode | Output |
| ---: | ---: | ---: | ---: | ---: |
| 8,070 cold | 29.961 s | 269.4 | 23.76 | 128 |
| 8,070 repeat | 27.962 s | n/a | 23.63 | 128 |
| 8,072 long | n/a | 283.5 | 24.54 | 861 |

Load time is consistently 29-30 s.

### UI benchmark, prompt-cache-v1 (completed)

Job `2026-11-12_135342_app-benchmark-916e0dd4`, 15,198-token prompt, 2/2 samples:

| Case | TTFT | Prefill | Output | Correct |
| --- | ---: | ---: | ---: | :---: |
| Cold | 76.578 s | 198.63 | 15 | yes |
| Repeat | **0.157 s** | 31.25 (4 new) | 15 | yes |

Accuracy 1.0, model retired, peak dedicated 20,186,345,472 B, peak shared
121,593,856 B. The aggregate 23.48 TPS averages cold and warm; it is not decode
speed.

### UI benchmark, speed-v1 (failed)

Job `2026-11-12_155357_app-benchmark-87fea60f`, 0/3 samples:

- Error: `shared GPU growth hard limit`.
- Peak dedicated 19,614,121,984 B.
- Peak shared **1,236,783,104 B** versus a 256 MiB hard trigger.
- Minimum available RAM 7,097,450,496 B.

Earlier UI attempts failed on C: free-space admission (15 GiB required) and on
dedicated-GPU headroom with CPU16/ubatch1024. Details are in
`evidence/ui/failed-*-summary.json`.

## 6. Evidence that rules out configuration and artifacts

1. **Identical argv.** `cache-off-v1` (CPU16, cache0/checkpoints0, ubatch512,
   load none) normalizes to the accepted 2026-11-08 argv except model paths.
   Result: 23.76 tok/s, not 73.77.
2. **Engine unchanged.** All runtime DLLs match the retained build receipt,
   including `llama.dll` SHA256 `357453...`.
3. **Model unchanged.** Both library copies have SHA256 `0bbcf3...`.
4. **Not a warmup artifact.** 861-token generation still measured 24.54 tok/s.
5. **Not cache flags.** Cache-on 25.13 vs cache-off 23.76 at 8K.
6. **Not CPU17.** CPU16 cache-off was 23.76; one extra CPU layer is not 3x.
7. **Not CPU throttling.** `% Processor Performance` was 118.9% under decode.
8. **Not GPU power cap.** GPU reached 297 W and 100% utilization.
9. **Draft acceptance is lower** (57-65% vs 73%) but cannot explain a 3x
   per-forward slowdown on its own.

Remaining difference: host state and/or an unmeasured engine-path interaction.
The accepted run and the current run used the same binary, model, argv and
hardware, but different dates and host conditions.

## 7. How prompt caching works in this stack

Strata does not implement a cache. It configures and drives llama.cpp's server
prompt cache.

### Configuration and request flags

- `--cache-ram 4096`: a cap on host RAM for serialized prompt states, not a
  preallocation.
- `--ctx-checkpoints 8`: up to 8 checkpoints per slot, default minimum spacing
  8192 tokens (`--checkpoint-min-step` unset).
- `cache_prompt` defaults to **true** in `server-task.h:78`. The controller
  proxies interactive bodies unchanged (`model_controller.py:596`), so normal
  chat gets prefix reuse.
- The benchmark service forces `cache_prompt=false` for every suite except
  `prompt-cache-v1` (`benchmark_service.py:309`), so speed/quality suites are
  cold by design. The adapter maps the protocol field at
  `benchmark_registry.py:71`.

### Save and load

- On slot selection, `update_cache` triggers `prompt_save`
  (`server-context.cpp:1881-1898`).
- `server_prompt_cache::alloc` (`server-task.cpp:1756`) skips duplicates, removes
  cached prompts fully contained in the new prompt, and evicts oldest entries
  until the new state fits the 4 GiB cap. Entries are keyed by token prefix.
- `server_prompt_cache::load` (`server-task.cpp:1838`) computes the longest common
  prefix, requires `f_keep >= 0.25`, and picks an entry that improves both
  `f_keep` and `f_sim`. It restores target and draft states, consumes the entry,
  and the server evaluates only the suffix.
- Eviction is oldest-first, not true LRU; the cache is per process/slot and is
  lost on unload.

### Checkpoints

CyberTiel is hybrid/recurrent, so its recurrent state cannot be rewound.
Checkpoints snapshot the non-rollbackable parts:

- Created only for completion tasks and only when the model supports full/RS
  rollback or uses SWA (`server-context.cpp:4391-4415`).
- ~62.8 MiB each; up to 8; duplicates at the same token count are superseded and
  old ones evicted (`server-context.cpp:2720-2790`).
- Restore loads the checkpoint at or before the reused position; observed
  12,794 cached tokens and 4 new tokens at 12.8K.

### Observed effect and limits

- 8K: 30.331 s cold -> 0.150 s warm.
- 15K: 76.578 s cold -> 0.157 s warm.
- 12.8K: 137 ms TTFT while decode stayed ~20 tok/s.
- Only prefix reuse; early edits invalidate the suffix. 4 GiB includes
  checkpoints, so long multi-branch conversations can evict entries.

Untested cache knobs for the plan: lower `--checkpoint-min-step` (2048-4096) for
branch reuse, larger `--cache-ram` for multiple long branches, and
`--cache-idle-slots` behavior with `--parallel 1`.

## 8. Benchmark guard behavior

- Admission requires **15 GiB free on C:** plus the estimated output size on the
  runtime drive (`benchmark_service.py:313-314`).
- Dedicated VRAM reserve is 1 GiB.
- Shared GPU growth hard limit is **256 MiB**; sustained growth is 128 MiB over
  0.5 s (`interactive_guard_settings.py:18-20`).
- `prompt-cache-v1` passed with 121 MB shared; `speed-v1` aborted at 1.24 GB
  shared.
- Guards must not be weakened. Any plan that changes throughput must show it
  still passes the prompt-cache suite and the guards.

## 9. Hypotheses to research

Ranked, with what the repository can and cannot prove.

### H1. Host/WSL state (highest confidence, unproven)

Evidence for: identical argv/engine/model; 3x drop in both prefill and decode;
CPU ~11 cores busy; GPU 83%; pages input 208/s average, 2,004/s max; WSL 12 GB VM
and 24 vCPUs; no reboot/shutdown replay was performed.

Research in repo: `tooling/wsl-memory/`, `docs/operations/`, `.wslconfig`
references, any dated host notes between 2026-11-08 and 2026-11-12.

What would confirm: a clean-host replay (WSL stopped, reboot, no GPU consumers)
returns near 74/772; or host logs show a WSL/memory/power change between dates.

Plan if confirmed: executor runs the exact accepted argv on a clean host; if
throughput returns, codify a pre-benchmark host precondition (WSL stopped, free
C:, no GPU consumers) and keep model flags unchanged.

### H2. MTP draft path (medium)

Evidence: acceptance fell 73% -> 57-65%; mean accepted length 2.46 -> 2.14; draft
ubatch 32; current per-forward time is ~105 ms versus ~33 ms historically (derived from
eval time and mean accepted length).

Research: `native/llama.cpp/common/speculative.cpp`, `common/sampling.*`,
`src/llama-*` MTP hooks, `native_*checkpoint` headers, `--spec-draft-*` handling.
Look for state restoration or sampling changes that make drafts slower or less
accurate. Check whether cache/checkpoints serialize and restore draft state
correctly (`prompt_save`/`load` include `ctx_dft`).

Plan if confirmed: change draft sampling/ubatch or restore path; validate
acceptance and decode with MTP on/off.

### H3. CPU expert path / memory locality (medium)

Evidence: CPU model buffer 5.2-5.5 GiB; ~11 cores busy; CPU17 vs CPU16 did not
change decode; prefill is also 3x slower, which points beyond a single CPU layer.

Research: expert-stream loader patch
(`src/cybertiel_stream_expert_upload.hpp`, `src/llama-context.cpp`,
`src/llama-moe-cache.cpp`), `--override-tensor` semantics, `--load-mode none`
allocation, `--no-op-offload`, pageable workspace guards. Look for any path that
re-uploads or re-reads CPU experts per token, or that serializes CPU/GPU work.

Plan if confirmed: adjust expert residency/upload strategy without changing
weights or quantization; validate prefill and decode separately.

### H4. Vulkan/GPU scheduling and memory pressure (medium)

Evidence: prefill and decode both ~3x slower; GPU 83% average, 100% max, 297 W;
shared GPU growth reached 1.24 GB in a long run; `ggml-vulkan` and workspace
patches exist in the trees.

Research: `native/llama.cpp/ggml/src/ggml-vulkan/`, `native_workspace_*`,
`native_context_*`, graph reuse logs, buffer sizes, `GGML_VK_*` environment
handling, and the difference between the runtime and workspace trees.

Plan if confirmed: change allocation/synchronization or graph settings; verify
VRAM/shared growth and both throughput phases.

### H5. Measurement/protocol artifact (low)

Evidence against: accepted 73.77 over 5,215 tokens; current 24.54 over 861;
identical argv. Not an artifact. Still check that timings come from the same
`predicted_per_second` field and that the benchmark protocol did not change.

### H6. Driver/OS/power change (low-medium)

Evidence: CPU boosts to 118.9%; GPU reaches 297 W; driver version 31.0.14000.58004
is old but the repository cannot prove it was unchanged since 2026-11-08.

Research: any dated host notes or receipts in the repo; otherwise treat as an
executor check.

## 10. What your one-shot plan must contain

1. **Ranked diagnosis** with confidence and the exact repository evidence for and
   against each hypothesis.
2. **Change list**: file path, function/line, old value/behavior, new
   value/behavior, and rationale. Separate independent A/B steps from combined
   changes.
3. **Ordered execution phases** for the executor: host precondition, baseline,
   one change at a time, measurement, decision gate.
4. **Validation matrix** with exact commands, expected metrics and pass/fail
   thresholds. Include:
   - prompt-cache cold/warm TTFT at 8K and 15K;
   - decode at 8K and 12K over >=512 generated tokens;
   - prefill at 8K and 12K;
   - MTP acceptance;
   - peak dedicated/shared VRAM and minimum available RAM;
   - UI `prompt-cache-v1` 2/2;
   - UI `speed-v1` completion if guards allow.
5. **Guard analysis**: prove no RAM/VRAM/shared-GPU/ownership guard is weakened;
   include the 15 GiB C: admission, 1 GiB VRAM reserve, 256 MiB shared hard
   trigger.
6. **Rollback**: exact revert steps and the condition that triggers them.
7. **Falsification**: what result would disprove each hypothesis.
8. **Non-goals**: no quantization, context, KV precision, expert, MTP or sampling
   reduction; no 74/772 claim until reproduced; no cache regression.

## 11. Experiment matrix for the executor

Design the plan around these, in order, one variable at a time:

| Phase | Variable | Compare | Success signal |
| --- | --- | --- | --- |
| 0 | Host precondition | WSL stopped/reboot vs current | Decode and prefill move toward 74/772 |
| 1 | Baseline replay | cache-off CPU16 exact argv | Reproduces accepted numbers or not |
| 2 | MTP | on vs off, same placement | Decode and acceptance |
| 3 | Threads | 16/12 vs 12/12 vs 8/8 | Decode CPU utilization |
| 4 | Ubatch | 512 vs 256 | Prefill/decode and VRAM |
| 5 | CPU layers | CPU16 vs CPU17 vs CPU18 | Decode and benchmark shared growth |
| 6 | Cache branch | identical vs 9K branch in 15K | TTFT with `checkpoint-min-step` 2048 |
| 7 | Cache size | 4 GiB vs 8 GiB | Multi-branch TTFT and RAM |

Do not combine phases; each phase must have a decision gate.

## 12. Non-negotiable constraints

- Preserve UD-Q4_K_XL, all experts, 131072 context, Q8 K/V, MTP and sampling.
- Do not weaken RAM, commit, VRAM, shared-GPU or ownership guards.
- Keep the prompt-cache win; any change must keep `prompt-cache-v1` at 2/2.
- Do not claim 74/772 as current until reproduced.
- No model load, benchmark or build in your research environment.
- The repository is private; do not exfiltrate evidence or credentials.

## 13. Evidence index

| File | What it proves |
| --- | --- |
| `measurements.json` | Machine-readable summary of every number below |
| `evidence/manual/cache-on-cpu17-plan.json` | CPU17 cache-on argv |
| `evidence/manual/cache-on-cpu17-stderr.txt` | 12.8K cold/warm, acceptance, buffers |
| `evidence/manual/context-curve-plan.json` | Context-curve argv |
| `evidence/manual/context-curve-stderr.txt` | 4K/8K/12K logs |
| `evidence/manual/cache-off-cpu16-plan.json` | Exact accepted argv except paths |
| `evidence/manual/cache-off-cpu16-stderr.txt` | 23.7 tok/s replay |
| `evidence/manual/long-decode-cpu16-plan.json` | Long-generation argv |
| `evidence/manual/long-decode-cpu16-stderr.txt` | 861-token decode |
| `evidence/ui/prompt-cache-summary.json` | Passing 2/2 UI suite |
| `evidence/ui/prompt-cache-telemetry.json` | Peak VRAM/RAM for the pass |
| `evidence/ui/speed-v1-failed-summary.json` | Shared-GPU abort |
| `evidence/ui/speed-v1-failed-telemetry.json` | 1.24 GB shared growth |
| `evidence/ui/failed-*-summary.json` | Earlier admission/VRAM failures |
| `evidence/historical/accepted-2026-11-08-result.json` | Accepted argv/run |
| `evidence/historical/accepted-2026-11-08-timings.txt` | 772/73.8 timings |

## 14. Glossary

- **Managed identity**: a named, reviewed argv in `cybertiel_model.py`; the
  catalog profile pins its JSON and SHA256.
- **cache-none**: load mode `none`; it does **not** mean cache off.
- **cache-off**: `--cache-ram 0 --ctx-checkpoints 0`; no prompt reuse.
- **CPU16/CPU17**: number of gate/up expert layers placed on CPU via
  `--override-tensor`.
- **f_keep / f_sim**: cached-prompt retention and new-prompt coverage fractions
  used by `server_prompt_cache::load`.
- **Checkpoint**: serialized non-rollbackable hybrid state, ~62.8 MiB each.
- **Shared GPU growth**: VRAM spilled into shared system memory; the benchmark
  guard aborts at 256 MiB growth.

## 15. Output format

Produce a single Markdown plan with these sections:

1. Diagnosis and confidence.
2. Exact change list (file:line, old -> new).
3. Ordered executor phases and decision gates.
4. Validation matrix and pass/fail thresholds.
5. Guard and rollback analysis.
6. Risks and falsification.
7. Non-goals and claims policy.

Do not include code edits or patches; describe them precisely enough to apply.
Do not include execution results you did not measure.

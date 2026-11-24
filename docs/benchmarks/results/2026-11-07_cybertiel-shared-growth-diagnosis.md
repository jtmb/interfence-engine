# CyberTiel shared-GPU growth: retained-evidence diagnosis

Date: 2026-11-07,22:30 America/Toronto. **Read-only analysis; no new model run.**

This is the selection-time diagnosis. The flag was subsequently implemented and
run once: it stayed within resource guards but failed code correctness. See the
[22:35 host-screen outcome](2026-11-07_cybertiel-no-op-offload-host-screen.md).
The original correlation receipt below was not rewritten.

## Finding and confidence

The growth tracks **Vulkan host-visible compute and prompt-time transfer/staging
work**, not merely the static GPU weight pool. This is the best-supported source
class, not a byte-level attribution to one allocation. Existing PDH samples are
adapter-wide and the retained logs contain no per-allocation memory-logger events.
They do not prove model-specific spill, a driver fault, or a single exclusive
allocation responsible for all growth.

Select one distinct scheduling/workspace candidate: **add only
`--no-op-offload` to the original CPUgate/up22, ubatch128 vision control**.
Do not combine it with gate/up23 or ubatch64/256. It is selected, **not implemented
or executed** in this step; no profile, guard, model, build or service was changed.

## Correlation across the four retained witnesses

`scripts/benchmarks/analyze_cybertiel_shared.py` reads only the retained JSON and
stderr. It records input hashes, memory transitions, phase timestamps, first
threshold crossing, logger coverage and previous candidate usage.

| Witness | Target Vulkan_Host compute | Peak shared growth over initial adapter sample | First >128MiB growth, telemetry seconds from pre-resume sample | Outcome |
| --- | ---: | ---: | ---: | --- |
| CPUgate/up22, ubatch128 |36.27MiB |143.085938MiB |22.000 |Sustained shared-growth stop |
| CPUgate/up22, ubatch64 |18.27MiB |91.863281MiB |Never |Complete generation; code oracle failed |
| CPUgate/up22, ubatch256 |72.28MiB |261.214844MiB |16.672 |Immediate shared-growth stop |
| CPUgate/up23, ubatch128 |36.27MiB |143.085938MiB |23.640 |Sustained shared-growth stop |

All four initially rise approximately16.414MiB while loading/uploading weights.
Larger growth appears around context/workspace initialization and first prefill.
For the two ubatch128 runs, the late transition is identically
109.335938 ->143.085938MiB, a further33.75MiB, several seconds into prompt work.
Moving another288MiB of model weights to CPU did not change this plateau.
Ubatch256 crosses immediately near its first prompt/workspace reservation;
ubatch64 stays below the shared-growth limit but remains quality-ineligible.

The logs place first prompts at16.156819s,18.829986s,16.375510s and17.537797s,
respectively. Target host workspace is re-reserved shortly afterward. The
ubatch128 threshold crossings are approximately5.8s and6.1s later. These are
coarse correlations: native log elapsed time and telemetry monotonic time have
different epochs. The analysis anchors telemetry to the last consumed sample
before resume, not an exact process-start event. Allow roughly a0.25s sample
interval plus unrecorded resume/collection delay; do not claim exact millisecond
alignment, especially for ubatch256's near-boundary event.

KV/MTP/projector settings were fixed across the arms. The main GPU model buffer
was14,770.16MiB except the gate/up23 arm at14,482.16MiB. This isolates the failed
static-weight hypothesis: less weight allocation did not remove the same shared
growth. It does not establish that all possible capacity pressure is absent.

## Pinned source explains why these allocations exist

Inspected source root:
`D:\Codex\strata\model-console\loader-build\source\llama.cpp-abb76ab380c7f3f731e365a859fb4cc64e939bb8\`.
The source archive SHA256 was verified as
`2e7b15ac1b42a02c0c5256f3268b312cae60d2ad7b98354ccb567a7182ffeb33`.
All nine inspected source files matched that archive byte-for-byte. This is
source-path evidence, not a captured runtime allocation trace.

- `src/llama-context.cpp:506–519`: CPU compute uses the first GPU's host-buffer
  type when available, to accelerate intermediate transfers. Thus CPU weight
  placement does not imply all temporary CPU compute is ordinary unmapped RAM.
- `ggml/src/ggml-vulkan/ggml-vulkan.cpp:13273–13286`: `Vulkan_Host` allocation
  calls `ggml_vk_host_malloc`, described by the backend as pinned memory.
- `ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp:282–327`: that function requests
  Vulkan host-visible/coherent memory, preferring host-cached memory.
- The same buffers file,387–404: device/context synchronous staging buffers grow
  on demand and are host-visible/coherent. These are distinct from static weights.
- `ggml-vulkan.cpp:13374–13404`: an asynchronous write from an unrecognized
  non-pinned source falls back to a context staging allocation sized to the copy.
  Its read-side counterpart is at13430–13460.
- `ggml/src/ggml-backend.cpp:1115–1127`: with operation offload enabled, a
  supported host-weight operation may be scheduled on a higher-priority GPU.
  CPU tensor residency alone is therefore not a guarantee of CPU execution.
- `ggml-vulkan.cpp:16178–16181,16316–16326` and
  `ggml-vulkan-debug.cpp:769–781`: the default offload threshold is32; MUL_MAT_ID
  uses its token/batch dimension for that decision. Prefill batches can qualify
  even while small decode steps do not.
- `src/llama-context.cpp:2785–2866`: the ordinary expert-copy callback can upload
  consecutive selected expert ranges through `ggml_backend_tensor_set_async`.
  This exists without enabling the separate MoE expert-cache feature.
- `common/arg.cpp:2968–2974`, `common/common.cpp:1785`, and
  `llama-context.cpp:724–729`: `--no-op-offload` disables that scheduler promotion
  path, rather than changing weight quantization or removing model operations.

The custom16MiB loader-upload patch bounds model-loading transfers. It does not
bound every later runtime transfer made by expert-copy or scheduler paths. The
retained logs do not identify which specific expert ranges actually used those
paths, so do not assert that expert uploads alone account for the measured peaks.

## Selected candidate and falsifiable expectation

**Single performance delta:** append `--no-op-offload` to the validated original
vision control on the owned benchmark port. Keep CPUgate/up22, ubatch128,
batch512, eight threads,131072 context, Q8 target/draft caches, MTP3/draft-ubatch32,
projector, loader, sampling, thinking, prompt and oracle unchanged.

Rationale: prevent supported host-weight prefill operations from being promoted
back to GPU, potentially avoiding transient expert transfers and staging. The
source mechanism is distinct from moving another layer's static weights or
reducing ubatch. All26 prior dated CyberTiel arm results inspected had
`--no-op-offload` absent; this is not a failed-configuration replay.

Tradeoffs: more actual CPU computation may slow prefill or increase CPU workspace
and RAM pressure. Remaining CPU/GPU intermediate transfers still exist, and
Vulkan_Host buffers may persist or grow. Different kernels can change rounding;
unchanged weights are not proof of identical outputs. No memory/TPS benefit or
retained capability is promised.

For a later bounded candidate screen, preserve all existing strict resource and
correctness gates. Success requires a complete independently correct reply under
those guards, then the separate matched/sustained/native/Doom gates before any
promotion. A guard stop, wrong answer, timeout or unconfirmed retirement is a
retained failure, never permission to raise limits or replay automatically.

To narrow attribution during that future candidate (not a performance change),
the pinned source supports `GGML_VK_MEMORY_LOGGER=1`: runtime enablement at
`ggml-vulkan.cpp:5289`, host/device allocation/deallocation accounting in
`ggml-vulkan-debug.cpp:15–46`, and the release-capable log macro in
`ggml-vulkan-types.h:1144`. Current runner environment validation deliberately
rejects that override. Enabling it later needs a narrowly validated, bounded
diagnostic path; do not bypass that validation or rebuild/replace the runtime.
Keep the8MiB existing per-log bound and do not treat instrumented timings as a
matched speedup. The logger's host/device flags are not equivalent to WDDM
residency attribution, so even it will not identify every adapter-wide byte.

## Reproduction and evidence

Read-only analysis, from the workbench on WSL:

```sh
python3 -B scripts/benchmarks/analyze_cybertiel_shared.py --root /mnt/d/Codex/strata/benchmarks/2026-11-07
```

Private correlation receipt:
`D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_223043_775505_cybertiel-shared-growth-correlation.json`
(15,738bytes). SHA256:
`05ba71fce88666e9296088d270450536c9a2b2c3570b04a3201345bb4df08294`.
It retains all four input result/log hashes, derived transitions and checked
source hashes. Independent assertions verified the workspace-size sequence,
identical143.0859375MiB peaks,288MiB model-buffer difference, absent allocation
events, clean prior retirement and no prior selected-flag arm. No inference or
GPU initialization was needed and no old evidence was rewritten.

See the earlier [placement outcome](2026-11-07_cybertiel-gate-up23-host-screen.md)
and [microbatch outcomes](2026-11-07_cybertiel-ubatch-host-screen.md). No matched
optimization or Doom improvement is established. Toshiba's physical-wake blocker
remains unchanged; no TV was contacted in this diagnosis.

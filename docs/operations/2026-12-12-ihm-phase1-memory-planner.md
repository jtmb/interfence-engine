# IHM Phase 1: MoE memory planner and resident-fit verdict (2026-12-12)

Interfence Hybrid MoE (IHM) aims to run Qwen4-35B-A3B at 30 tok/s or more decode
on the GTX 1660 Ti 6 GB / Ryzen 9 5900X / 16 GB DDR4-2133 host. Phase 1 asks one
question before any engine work starts: can the weights that every token reads
stay in RAM or VRAM, so that decode never reads them from the SATA drive?

The earlier Strata Compact run did not meet that condition. It streamed 4,085 of
10,240 experts and the whole PLE table from the drive and decoded at 2.1 tok/s
(see [the NVIDIA qualification record](2026-12-10-nvidia-1660ti-qualification.md)).

## What was built

### The planner

[`scripts/runtime/moe_memory_planner.py`](../../scripts/runtime/moe_memory_planner.py)
is a CPU-only planner.

- **Reads headers only.** It reads a bounded prefix of a local file, or a growing
  range read (2, 8, 32, 48 MiB) of a remote file pinned to a full commit. For
  remote files it checks the declared size through `Content-Range`. It never
  reads weights, loads a model, or creates a GPU context.
- **Live budget.** `--probe` samples RAM through psutil and VRAM through
  `nvidia-smi --query-gpu`. Both are read-only.
- **Complete splits only.** A split model must be passed with every shard. The
  planner checks `split.count`, `split.no` and `split.tensors.count`, and
  refuses a missing shard instead of planning without it. Example: the separate
  PLE file.
- **Tensor roles, not model names.** Each tensor is grouped by role:

  | Role | How it is recognised |
  |---|---|
  | Routed experts | `blk.N.ffn_*_exps.*` |
  | NextN/MTP blocks | layer at or above `block_count - nextn_predict_layers` |
  | Host table | `token_embd` |
  | File-backed lookup table | `per_layer_token_embd` |
  | Dense GPU weights | everything else, including shared experts |

- **State from metadata:**
  - KV for the non-recurrent main layers (`attention.recurrent_layers`).
  - Sparse-attention indexer rows. By default these are 2 values (raw and
    pooled key) when `compress_ratios` pools, as in the qwen4exp k-pool layout.
    A scalar ratio is handled. `--indexer-row-values` overrides this for layouts
    that store more.
  - Gated-delta-net recurrent state from the `ssm.*` keys.
  - The planner reproduces the known 131,072-token q8_0 figures: 1,360 MiB KV,
    340 MiB indexer, and 62.8 MiB recurrent state.
- **MTP (`--mtp`) models the separate draft context:**
  - The NextN layer's KV and indexer use the draft cache types, which default
    to F16 in llama.cpp (`--mtp-type-k/v`).
  - Every recurrent layer keeps `1 + draft n_max` rollback rows (`n_rs_seq`;
    default 3, so 4x).
  - At 131,072 tokens q8_0 this raises the state from 1,763 to 2,271 MiB.
- **Placements.** Each placement is solved twice, once for each way of holding
  the lookup table:

  | Placement | Experts |
  |---|---|
  | `cache` | All experts in RAM. Spare VRAM becomes `--moe-cache-mib`. |
  | `split` | Whole expert layers go to the GPU exclusively, as with `--n-cpu-moe N`: a contiguous run of trailing layers, stopping at the first one that does not fit. |

  | Lookup | Host charge |
  |---|---|
  | `lazy` | A hot-row cache plus touched file pages (64 + 256 MiB). |
  | `resident` | The whole table (10.73 GiB) in RAM. |

  Each result reports the fit, the exact RAM and VRAM shortfall, the available
  RAM required, and the routed-expert host traffic per token at the target rate
  under uniform routing.
- **Verdict:**
  - `go`: a resident-lookup placement fits.
  - `conditional`: only lazy-lookup placements fit.
  - `no-go`: nothing fits.

  Lazy is never enough for `go`. On 2026-12-06, lazy mmap PLE decoded 2.8x
  slower than resident, and that is unmeasured on this path
  ([lesson](../memory/qwen4-resident-ple-engine-no-mtp.md)).
- **Assumed inputs.** Overheads that only a live load can measure are inputs
  with stated defaults, to be replaced by Phase 2 measurements:

  | Input | Default |
  |---|---|
  | GPU runtime | 300 MiB |
  | GPU compute | 600 MiB |
  | Host runtime | 700 MiB |
  | Saved guard | 200 MiB |
  | Margin | 512 MiB |
  | Host bandwidth | 34.1 GB/s × 0.6 |

  The bandwidth and compute defaults describe this host; override them for
  other hardware.
- **Not counted:**
  - PLE conv-history rows (small).
  - CPU repack buffers. The 2026-12-06 Q4_K_M load measured 4.2 GiB of them; it
    is unknown whether this applies to IQ1/IQ2 experts.

### The tests

[`scripts/checks/test_moe_memory_planner.py`](../../scripts/checks/test_moe_memory_planner.py)
has 19 CPU tests on synthetic GGUF headers. They cover:

- **Parsing:** tensor extents, truncation, and duplicate refusal.
- **Shards:** missing, extra, undeclared and duplicated shards.
- **Remote reads:** the pinned-range checks and the growing read.
- **Roles and state:** tensor roles, hand-computed state, the 128K KV and
  indexer figures, MTP draft types and rollback rows, and scalar and overridden
  indexer layouts.
- **Placements and verdict:** both placements, lazy versus resident, the
  `conditional` verdict, exact shortfalls, a split stopped by a large final
  layer, and traffic.
- **Output safety:** refusal of output outside the artifact root, and of
  overwrites.

## Inputs

- **Model.**
  [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)
  at revision `3260a77d6f04ad2a5b227b1915b6a1d148140fad`:
  - Shard 1 headers of UD-IQ1_S, UD-IQ1_M, UD-IQ2_XXS and UD-IQ2_XS.
  - The shared IQ4_NL PLE shard: 11,520,258,240 bytes, 160,003,584 rows of
    72 bytes, 16 rows per token, so 1,152 useful bytes per token.
- **Host.** Live probes on 2026-12-12 between 10:25 and 10:34
  America/Toronto, with other workloads left running:
  - RAM: 15.93 GiB total. Five samples of available RAM: 4.13, 5.11, 5.30, 5.12
    and 4.95 GiB.
  - VRAM: 6,144 MiB total, 742 MiB in use.
  - About 7-8 GiB of RAM is private memory of desktop applications (OpenCode,
    browsers, Dropbox, Discord, Defender) and the system.

## Results on the probed host

The figures below are for 131,072 tokens of context with q8_0 KV and MTP off,
unless a row says otherwise. "Available RAM required" includes the 200 MiB guard
and the 512 MiB margin.

| Quant | Experts GiB | Expert MB/token | Mode (n-cpu-moe) | Required, lazy PLE GiB | Required, resident PLE GiB | VRAM need GiB | Host GB/s at 30 | Host read ms/token |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| UD-IQ1_S | 6.89 | 231 | split (35) | 7.84 | 18.26 | 5.07 | 5.9 | 9.7 |
| UD-IQ1_S | 6.89 | 231 | cache | 8.85 | 19.27 | 4.06 | 5.8 | 9.4 |
| UD-IQ1_M | 7.89 | 265 | split (35) | 8.84 | 19.26 | 5.07 | 6.9 | 11.3 |
| UD-IQ2_XXS | 8.67 | 291 | split (37) | 9.86 | 20.28 | 5.03 | 8.0 | 13.0 |
| UD-IQ2_XXS | 8.67 | 291 | cache | 10.63 | 21.05 | 4.26 | 7.8 | 12.7 |
| UD-IQ2_XS | 9.48 | 318 | split (38) | 10.93 | 21.35 | 4.96 | 9.0 | 14.7 |

### Other variants from the same matrix

Figures are for the split placement, lazy PLE, unless stated.

- **q4_0 KV at 131,072:** IQ1_S 7.07, IQ1_M 8.04, IQ2_XXS 9.09 GiB.
- **32,768 context:** IQ1_S 6.54, IQ1_M 7.64, IQ2_XXS 8.58 GiB.
- **MTP on at 131,072.** The NextN weights add 0.45 GiB, and the draft state adds
  508 MiB.
  - **Expert share:** the VRAM left for experts falls to 0.0-0.2 GiB. Split
    becomes `n-cpu-moe 40`, so every expert layer runs on the CPU.
  - **Required RAM:** IQ1_S 8.85, IQ2_XXS 10.63 GiB.
  - **VRAM:** IQ2_XS no longer fits (5.40 GiB needed).
  - **8,192 context:** with MTP, the GPU still holds 1.5-2.1 GiB of experts.

### Bandwidth

VRAM fits in every variant except IQ2_XS with MTP at 128K. At 30 tok/s, host
expert reads need 4.5-9.5 GB/s. That is 22-47% of the assumed sustained
bandwidth, or 7.4-15.6 ms of the 33.3 ms token budget. Uniform routing is the
conservative case.

## Verdict

### Probed 16 GB host: no-go

- **With resident PLE, it can never fit.** Every candidate needs 17.0-21.9 GiB
  available, and the machine has 15.93 GiB physical in total.
- **With lazy PLE, it does not fit at today's headroom.** The smallest
  requirements are 6.54 GiB (IQ1_S, 32K) and 7.07 GiB (IQ1_S, 128K q4_0 KV),
  against 4.13-5.30 GiB measured.

Under the standing rule, workloads keep running, and the planner does not count
on closing applications. Starting without a fit would place weights in mapped
pages that Windows evicts. Every miss would then read the drive again, which is
the failure measured on 2026-12-10.

So on this 16 GB machine, the PLE table must stay lazy, whatever else changes.
Whether lazy PLE reads can keep decode at 30 tok/s is unmeasured on this path.
It was 2.8x slower than resident on 2026-12-06. Phase 2 has to measure it before
anything else.

### Hypothetical 32 GB host: go for three candidates

This case is computed, not measured: the same workloads with 16 GiB more RAM,
giving 21.1 GiB available.

- **Go, resident PLE:** IQ1_S, IQ1_M and IQ2_XXS fit at 131,072 with q8_0 KV,
  with or without MTP, and at 32K and 8K.
- **Thin margin:** IQ2_XXS with MTP leaves only 0.07 GiB of RAM to spare in the
  resident case.
- **IQ2_XS:**
  - Conditional (lazy PLE only) at 128K q8_0.
  - Go (resident split) at 128K q4_0 KV, at 32K, and at 8K with MTP.
  - No-go with MTP at 128K, because VRAM does not fit.

### Options that turn Phase 2 into a go

1. **32 GB RAM (2×16 GB DDR4). Recommended.** It is the only option that keeps
   the PLE table resident (see the hypothetical case above). It needs no
   lazy-PLE speed assumption.
2. **Stay on 16 GB with lazy PLE.** This needs 6.5-8 GiB available (IQ1_S/IQ1_M
   at q4_0 KV or 32K), which means an owner-chosen lighter workload at load
   time; no agent closes applications. It needs a hot-row PLE cache and
   asynchronous prefetch (Phase 4 work, moved forward) to have any chance at
   30 tok/s, and the 2.8x lazy penalty measured earlier has to be beaten first.
3. **Lowest quality tier first.** IQ1_S has the smallest requirement but the
   largest quality loss. Unsloth reports about 80% top-1 agreement and some
   looping. It is a speed-ceiling probe only, never the offered profile without
   the frozen quality gates.

Phase 2 also needs separate owner authority. Each candidate downloads about
22 GB (main shard plus the shared 11.5 GB PLE file), and Phase 2 performs model
loads.

## Limits

- Overheads are planning defaults until a Phase 2 load measures compute
  buffers, CUDA context, host buffers, repack buffers and the mmap working set.
- The draft KV type of the integrated qwen4exp MTP context was taken from the
  llama.cpp draft default (F16), not from a load log.
- Traffic assumes uniform routing. Skew raises cache hits. The figure is the
  floor case, not a tok/s prediction.
- The 32 GB rows are arithmetic on a hypothetical budget, not measurements.
- The raw plan JSON stays private under `artifacts/moe-planner/`:
  - Round 1, superseded by the review findings:
    `2026-12-12_102535_ihm-phase1-iq2xxs-128k-q8/`,
    `2026-12-12_102611_ihm-phase1-matrix/`
  - Current:
    `2026-12-12_103319_ihm-phase1-matrix-r2/matrix.json`,
    `2026-12-12_103330_ihm-phase1-iq2xxs-128k-q8-r2/plan.json`

## Reproduce

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$R = 'unsloth/Qwen4-35B-A3B-GGUF@3260a77d6f04ad2a5b227b1915b6a1d148140fad'
& python -B scripts/runtime/moe_memory_planner.py --probe `
  --shard "${R}:UD-IQ2_XXS/Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf=11876524128" `
  --shard "${R}:UD-IQ2_XXS/Qwen4-35B-A3B-UD-IQ2_XXS-00002-of-00002.gguf=11520258240" `
  --output artifacts/moe-planner/<run-id>/plan.json
& python -B -m unittest scripts/checks/test_moe_memory_planner.py
```

To plan for other hardware, such as a 32 GB host, pass `--ram-available-mib`,
`--vram-total-mib` and `--vram-used-mib` instead of `--probe`.

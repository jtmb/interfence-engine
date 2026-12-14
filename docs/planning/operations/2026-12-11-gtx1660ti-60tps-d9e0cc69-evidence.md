# GTX 1660 Ti 60 tok/s goal — execution evidence

Main card `mxjbuvyu-61-amg4og`; engine screen `mxjbzotj-68-fzxoew`.

The initial copy of
`docs/planning/operations/2026-12-11-gtx1660ti-60tps-d9e0cc69.md`, in
commit `120992a`, was byte-identical to the independently accepted plan.
That original file's SHA-256 was
`fde8fe8f9cad03a5cefe6d7dacff7feff3a167e028d6ba2c317491b70a15da59`.
The active revision adds the owner's recurring research/build/test direction
without changing the acceptance requirements.
Earlier live decode and SVG evidence is in
`docs/benchmarks/results/2026-12-11_ornith-pelican-decode.md`.

## Guarded test boundary

The saved stop was `stopped_requires_review`, matched its original report and
contained the same recorded process identity. That report confirmed retirement
and named `Required telemetry watchdog timeout at unknown` as the reason.
The repository's `retryable_retired_stop` returned **false** for these exact
records. The installed controller's in-app browser health response showed
Ornith selected, `loaded: false` and `max_context: 131072`. There was no
listener on the controller's private backend port immediately before the
sensor probe. No stop record was cleared, no backend was started, and no
changes were deployed.

`GuardedTelemetry` now exposes its current collection step to the existing
watchdog before Event Log reads, PDH collection and each PDH counter format
call. After a successful validated sample it returns to `idle`. This changes
diagnostic attribution; sample order, freshness timestamps, deadline, floors,
and recovery policy are unchanged.

Eight bounded reads of the same adapter, with the model unloaded:

| Phase | Count | Median (ms) | Max (ms) |
| --- | ---: | ---: | ---: |
| System Event Log | 8 | 0.773 | 0.873 |
| PDH collection | 8 | 0.085 | 0.094 |
| PDH formatting, per counter | 56 | 0.001 | 0.003 |
| Whole sample | 8 | 0.895 | 1.017 |

All samples were fresh against the unchanged 1,000 ms watchdog. This verifies
idle reader behavior; the earlier timeout was not reproduced under these
conditions, and its cause remains unknown.

## Verification

- 48 focused CPU checks passed: device telemetry, guard policy and sample
  timing, event cursor, and Pelican completion handling.
- The existing blocked-sampler watchdog case passed with an isolated
  synthetic plan and an owned temporary directory. It used injected
  process and telemetry fixtures, so it did not load weights or start
  a real backend.
- The broader legacy guard suites could not pass on this host: they require
  private Qwen3.6 profile files and a historical fixture directory that are
  absent. The combined telemetry/allocation suite reported 67 fixture errors
  across 97 tests; the backend suite failed during import on the missing
  guarded profile. No production fixture or guard was replaced.

## Current acceptance

The best live result remains 26.435 tok/s with a valid, unedited Pelican SVG.
No eligible 60 tok/s candidate or near-filled 128K comparison exists. Live
screening requires a supported, independently reviewed resolution of the
preserved watchdog stop and a verified controller ownership boundary.

## Cold-sampler build probe

`docs/benchmarks/results/2026-12-11_ornith-cuda-batch-kernels.md`
records an 8.556 s first sampler graph with an empty cache and a 62.92 ms
first call with the same cache reused across processes. `cuobjdump`
found 146 `sm_61` and 146 `sm_80` PTX images and no native images in the
exact installed MMQ DLL. The installed stock DLL has `sm_75` PTX but
native images only for `sm_86` and `sm_89`.

With the model unloaded, a CUDA 12.4 compile-only trial added
`sm_75` native code compiled from `compute_61` alongside `compute_61`
and `compute_80` PTX for two sampler source files. An initial invocation
failed before compilation due to Windows command quoting; the corrected
batch wrapper built both files. `cuobjdump` verified all three images
in each object:

| Source file | Compile wall time | Native image |
| --- | ---: | --- |
| `top-k.cu` | 15.266 s | `top-k.1.sm_75.cubin` |
| `cumsum.cu` | 14.266 s | `cumsum.1.sm_75.cubin` |

A subsequent empty-cache pass built incremental graphs that add one
operation at a time. The first call of the graph adding `argsort`
took **5,232.93 ms**; the preceding warm graph took 0.098 ms. Adding the
first gather took **768.36 ms**, adding softmax **282.77 ms**, adding
cumulative sum **91.35 ms**, and the initial top-k graph **39.15 ms**.
Each figure is the first call of a graph that includes the earlier
operations; it is not a direct kernel trace. The completed graph
matched the CPU reference. The data prioritize native sort and gather
code over a rebuild of every CUDA translation unit. The raw timing
is retained as `sampler-stage-empty-cache.json` in the owned CUDA
probe directory.

Two bounded attempts to compile the full `argsort.cu` ended at their 45 s per-file
limit: the mixed PTX/native object and an `sm_75`-only object using the
same `compute_61` selection. The owned compiler trees were retired after
each timeout. Neither produced a verified sort object, so these trials
do not justify claiming a native sort candidate or relinking the
backend. The build receipts and compiler output are retained.

The trial did not link a backend or measure a model speedup.
Existing installed packages and the base model were unchanged.

### Isolated 40-column bitonic sort

The next trial extracted the vendored bitonic implementation verbatim,
outside the model engine, so the fixture did not instantiate unrelated
CUB sorts. It built the same code as `compute_61` PTX and as `sm_75`
machine code generated from `compute_61`. The launcher reported starting
each arm in a fresh process with its own empty CUDA cache. The retained
artifacts independently verify the requested images (`cuobjdump`),
timings, and indices; they do not record the initial cache state.

| Image | Build time (s) | First call (ms) | Warm median (ms) |
| --- | ---: | ---: | ---: |
| PTX | 10.750 | 51.395 | 0.0212 |
| Native | 9.906 | 0.853 | 0.0267 |

The returned index arrays were identical across arms for seven
40-column cases covering unique values, duplicates, equal values,
signed zeros, infinities, denormals, and NaNs. Each arm also passed
permutation checks and descending-order checks on the ordinary cases.
The first-call comparison is an isolated measurement. The 51 ms
first call of the extracted PTX fixture does not reproduce the
installed graph's 5.23 s stage, so the data do not attribute that
entire delay to compiling the bitonic instructions. The small warm
timing difference is reported; no warm non-regression is claimed.
No engine DLL was rebuilt or deployed.

## Smaller auxiliary CPU projections

The off-the-shelf draft did not fit in dedicated memory at the measured
target placement. As an independent feasibility test, the installed
MMQ package's CPU backend applied Q4_K synthetic output matrices with
4,096 inputs and 16,384 or 65,536 output rows. Each value is a median of
25 synchronized calls after the first call. The probe checked finite
nonzero output and compared the first result column across widths.

| Output rows | Matrix size | 1 thread, 1 / 4 columns (ms) | 6 threads, 1 / 4 columns (ms) |
| ---: | ---: | ---: | ---: |
| 16,384 | 36 MiB | 2.209 / 8.195 | 0.509 / 1.304 |
| 65,536 | 144 MiB | 9.370 / 30.579 | 4.285 / 5.489 |

This measures a projection with no encoder, draft body, tokenizer,
target synchronization, or competing model allocations. The small
head merits a coverage test on independent held-out traces; its 16,384
rows represent only 6.6% of the target vocabulary, and token frequency
and conditional prefix survival must be measured before selecting
that size. The larger CPU projection spent 4.285 ms for one column
without those other costs. No draft was trained or loaded. The raw
results are retained as `draft-projection-cpu.json` in the owned CUDA
probe directory.

### Reduced-vocabulary coverage

The native tokenizer from the installed MMQ package ran against a
temporary zero-tensor GGUF containing the exact base's validated
metadata. The package reported `vocab_only = 1` and skipped tensors.
The fixture was deleted after each run. No model context was created
and no weights were loaded.

A code-only screen chose vocabulary IDs by frequency on 1,862,034
Python standard-library tokens and evaluated on a disjoint file-hash
split of 86 files (485,691 tokens). The 16,384-ID set covered
98.14% of held-out tokens and 87.36% of sliding eight-token prefixes.
An oracle that always guesses the right in-support tokens would
commit 8.311 tokens per step.

The second screen chose one shared set using that code calibration
plus 2,000,000 tokens from the train shard of pinned
[WikiText-2 raw](https://huggingface.co/datasets/Salesforce/wikitext/tree/b08601e04326c79dfdd32d625aee71d232d685c3/wikitext-2-raw-v1).
The 62 test articles were disjoint from calibration (297,053 tokens).
Both public shards matched their published hashes. There were no
literal Pelican prompt hits. No held-out text went into the selected
sets. The 65,536-ID set used 10,920 ID-order entries after the
calibration counts were exhausted.

| Set | Held-out domain | Token coverage | All 8 in support | Oracle tokens/step (5th–95th document-bootstrap percentiles) |
| ---: | --- | ---: | ---: | ---: |
| 16,384 | Code | 95.91% | 75.30% | 7.549 (7.332–7.779) |
| 16,384 | Prose | 91.45% | 52.33% | 6.383 (6.177–6.589) |
| 65,536 | Code | 99.62% | 97.17% | 8.857 (8.819–8.893) |
| 65,536 | Prose | 99.32% | 95.00% | 8.744 (8.673–8.804) |

For the 16K set, the prose point estimate barely covers the illustrative
6.380 tokens/step needed for 60 tok/s if the Q4_K synthetic verification
ratio applies to the whole target and eight CPU projections are
serial. That budget already assumes perfect proposals and omits the
draft body, synchronization and rollback. The more expensive 65K
projection provides more coverage; its overall economics still need
actual verification and draft measurements. These small corpora do
not establish thinking, chat, tool-call, or near-128K behavior.
No draft was trained or loaded.

## VRAM over-commit localization (2026-12-12, session 912ae915)

Every run below used the same setup:

- Base model: the exact verified file (`5720d1f671b4…`, 5,629,108,704 B), its
  digest checked against the MOD-03 declaration by
  `scripts/benchmarks/ornith_kv_placement_abba.ps1`.
- Engine: `b13146-cuda12.4-mmq` (`96353e93…`).
- Request: the frozen Pelican prompt, greedy seed 42, thinking on, cap 8192.
- Runner: the guarded `scripts/benchmarks/ihm_screen.py`, with a 200 MiB floor
  and the saved commit stop. Every position retired cleanly with no guard stop.

The run directories are under `artifacts/ihm-phase2/`.

### Buffers at 131072 context

From the `-v` server log, load only:

| Buffer | Size |
| --- | ---: |
| `CUDA0` weights | 4,812.25 MiB |
| `CUDA_Host` weights (`token_embd`) | 545.62 MiB |
| `CUDA0` Q8 KV (8 full-attention layers) | 2,176.00 MiB |
| `CUDA0` recurrent state (24 linear-attention layers) | 50.25 MiB |
| `CUDA0` compute | 608.28 MiB |

That is 7,647 MiB of device buffers before the CUDA context, on a 6,144 MiB
card that had 347-500 MiB in use before each load. The server reports
`common_fit_params: failed to fit params to free device memory`. The new
per-process WDDM counter in the runner shows how much of it the driver placed
in system memory.

### Placement screens

| Run | Configuration | Shared GPU memory | Decode tok/s | Output |
| --- | --- | ---: | ---: | --- |
| `205321` / `205831` | A: installed 128K profile | 3,076 / 2,948 MiB | 24.20 / 24.28 | 1,559 tokens, SHA `d47e6ad69d`, natural stop |
| `205443` / `205636` | B: A + `--no-kv-offload` | 1,066 / 1,028 MiB | 21.42 / 21.51 | 1,724 tokens, SHA `90c8198cf1` |
| `210257` | B + `-ub 64` | 904 MiB | 21.46 | same as B |
| `210649` | A + `-ub 64` (compute buffer 536 MiB) | 2,824 MiB | 24.11 | same as A |
| `210506` | A at context 4096 (KV 68 MiB, compute 54 MiB) | 646 MiB | **41.13** | same as A (byte-identical) |

AB/BA positions in full. Prefill and first response are the engine's
`prompt_ms` for the 20-token prompt; requests are non-streaming. Wall time is
the whole request. Memory is per process after load, from the WDDM counters,
plus the runner's host samples.

| Pos | Arm | Load | First response | Prefill | Wall | Decode tokens / ms | Dedicated / shared | Peak private | Lowest available |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | A | 9.1 s | 531 ms | 37.7 tok/s | 64.9 s | 1,559 / 64,389 | 5,372 / 3,076 MiB | 9,210 MiB | 4,316 MiB |
| 2 | B | 24.7 s | 638 ms | 31.4 tok/s | 81.3 s | 1,724 / 80,429 | 5,430 / 1,066 MiB | 9,532 MiB | 4,134 MiB |
| 3 | B | 26.8 s | 571 ms | 35.0 tok/s | 80.7 s | 1,724 / 80,108 | 5,468 / 1,028 MiB | 9,533 MiB | 4,143 MiB |
| 4 | A | 31.8 s | 539 ms | 37.1 tok/s | 64.7 s | 1,559 / 64,161 | 5,500 / 2,948 MiB | 9,175 MiB | 4,589 MiB |

**Output difference between the arms.** Each arm is byte-identical across its
own two positions. The arms differ from each other, and both answers are valid
SVGs: `pelican_decode.verified_svg` accepts every answer listed in this
section. The answers diverge at character 103 (A draws the bicycle frame
first, B a background), and the reasoning lengths differ (704 against 736
characters), so the split starts early. The likely cause, not separately
tested, is that B computes attention on the CPU, so its arithmetic differs
from CUDA flash attention and a greedy near-tie flips. A runs at 4096 and
131072 context, and A at `-ub 64`, all keep the identical output, which fits
that explanation.

- **Placement alone costs 41%.** At 4096 context the output is byte-identical
  to the 128K control, so the 24.2 against 41.1 tok/s gap is placement and
  memory, not arithmetic.
- **Host KV is rejected.** It also moves the recurrent state to the host, the
  device compute buffer grows to 809-884 MiB, and about 0.9-1.0 GB still spills.
  It is slower in both orders.
- **The compute buffer scales with context, not micro-batch.**
- **No placement fits 128K Q8 in 6 GB with the full model on the GPU.**

### Verification cost without spill

Measured with `llama-bench` on the same model, Q8 KV, depth 1,536
(`2026-12-12_ornith-verify-cost-bench.jsonl`). The batched rows use 5
repetitions; `tg64` uses 3.

| Tokens per step | 1 | 2 | 4 | 8 | 16 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ms per step | 24.85 | 26.58 | 36.80 | 58.43 | 59.86 |

Plain decode (`tg64`) runs at 41.37 tok/s, 24.17 ms per token.

Required acceptance for 60 tok/s, assuming zero-cost drafts, a constant
per-position acceptance `p`, and expected committed tokens per step of
`sum(p^i, i = 0..k-1)`:

| Width | ms per step | Required committed tokens per step | Required `p` |
| ---: | ---: | ---: | ---: |
| 2 | 26.58 | 1.595 | 0.595 |
| 4 | 36.80 | 2.208 | 0.61 |
| 8 | 58.43 | 3.506 | 0.74 |
| 16 | 59.86 | 3.592 | 0.72 |

These numbers apply only to a spill-free placement, which the 128K
configuration cannot provide.

**Priced on the corrected baseline, the actual 131072 spilled placement,
speculation is a no-go:**

- One token costs 41.3 ms (24.2 tok/s), so 60 tok/s needs 2.48 committed
  tokens per step.
- The earlier session's measured 8-token verify at 128K costs 130.9 ms, which
  needs 7.85 of a possible 8 committed tokens: `p` of about 0.995.

`p` here is a per-position conditional acceptance. The drafter figures quoted
below are aggregate accepted/drafted ratios, which are not per-position
probabilities. The plan file says the same about the 47% figure. They show
the drafters' scale, not a direct comparison with `p`. The decisive evidence
for the drafters available at 128K is end-to-end: the n-gram runs below are
not faster than the control.

### Built-in draft-free n-gram speculation at 131072

| Mode | Decode tok/s | Drafted / accepted | Output SHA |
| --- | ---: | ---: | --- |
| `ngram-mod` | 23.15 | 690 / 44 (6%) | `5bda51f2f9` |
| `ngram-map-k` | 23.82 | 1,318 / 201 (15%) | `19de6f351c` |
| `ngram-cache` | 22.72 | 2,315 / 761 (33%) | `bbfcc1d6ad` |
| `ngram-simple` | 24.21 | 1,579 / 262 (17%) | `4115d62854` |

None is faster than the pooled control of 24.26 tok/s (3,118 tokens over
128.55 s); `ngram-simple` is 0.05 below it. All finished with a natural stop, and every answer passes
`verified_svg`. Every output differs from the control's `d47e6ad69d`, so these
modes do not preserve greedy byte-identity. The likely cause, not separately
tested, is that batched verification takes a different kernel path from
single-token decode.

### Bounds that follow

1. Plain decode of the 4.8 GB of device weights is bounded by 288 GB/s, about
   60 tok/s at 100% efficiency. The spill-free measurement is 41.1 tok/s.
2. The required 131072 Q8 configuration needs about 7.6 GB of device buffers,
   so it spills on this card and decodes at 24.2 tok/s.
3. Reaching 60 tok/s needs both of these:
   - a spill-free placement, which the required configuration rules out;
   - per-position draft acceptance of about 0.6 or more at width 2. The
     aggregate rates measured so far are 47% for an off-the-shelf 0.8B draft,
     which does not fit in VRAM; 33% for `ngram-cache`; and about 20% for
     real-ID neural drafts. These are aggregates, not per-position values (see
     above).

No measured or identified permitted path on this hardware reaches 60 tok/s
under the card's fixed constraints: the exact base, 131072 context, and Q8 KV.

### Go/no-go

- **No-go:** explicit host KV (`--no-kv-offload`) as shipped upstream.
- **No-go:** the built-in n-gram drafters at 131072.
- **No-go:** speculation priced on the corrected 128K baseline (above).
- **Owner decision, 2026-12-12:** retarget the card from 60 tok/s to
  recovering 128K decode toward the spill-free 41 tok/s.
- **Next candidate:** an engine change that keeps the KV cache on the host
  while the recurrent state and weights stay on the device. Upstream's flag
  moves both. The candidate must also explain the 809-884 MiB device compute
  buffer seen with host KV.

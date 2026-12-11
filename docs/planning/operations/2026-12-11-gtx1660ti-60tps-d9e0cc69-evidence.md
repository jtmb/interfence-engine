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

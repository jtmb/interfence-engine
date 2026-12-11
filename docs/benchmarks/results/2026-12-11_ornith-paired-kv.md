# Paired Q8 attention with frozen verification choices

`mxjjpgab-mr-vpmfej`. Compare A (two serial attention queries) with
B (one two-column vector launch) inside the width-two path of `536a28b`.
The vector kernel traverses the same keys for both queries and reuses
dequantized V across columns (`fattn-vec.cuh`, loops around 273 and
364). Physical K load counts were not measured. Keep three serial splits,
separate masks, the first two query columns, 8192 active KV positions,
131072 capacity and unchanged recurrent input capture and replay.

## Grouped run: isolated win, inconsistent stack

`171912_paired-kv`. After the stack, time eight layers of attention
alone, synchronized wall ms. All 128 trials matched the pinned serial
output for both columns in every layer. First call within arm and next
31 calls, already warmed by the stack:

| Arm | First | Median | Warm range |
| --- | ---: | ---: | ---: |
| A | 3.0534 | 3.0855 | 3.0042–3.1082 |
| B | 2.4132 | 2.3696 | 2.3404–2.4210 |
| B | 2.3631 | 2.3443 | 2.3268–2.4132 |
| A | 3.0802 | 3.0995 | 3.0186–3.1247 |

In the same process the full synthetic stack used 13 positions forward
then reverse: serial x8, A/B retaining one, A/B retaining two, then
width eight retaining one through eight. Each position ran ten times.
Check all paired calls and first/last of the others (116 of 260).
Warm median ms after first call, A to B:

| Order | Retain one | Retain two | Code ms/ID | Prose ms/ID |
| --- | ---: | ---: | ---: | ---: |
| Forward | 25.4611 → 34.9269 | 32.7279 → 25.3770 | 17.5829 → 18.9428 | 21.7924 → 24.6269 |
| Reverse | 36.5551 → 24.9018 | 24.9642 → 24.3325 | 19.3344 → 16.0189 | 25.2898 → 20.0156 |

Reverse A retaining one rose from 30.9214 to 40.1217 ms within ten
trials. The sign reversal disqualifies this grouped result. Admission
2158 MiB free, sampled minimum 2152 MiB. No workload was paused.

## Interleaved run: paired attention wins both orders

`172111_interleaved-kv`. To reduce drift between adjacent arms, traverse
all 13 positions once per round, 17 rounds forward then 17 reversed.
Check all 442 calls. Exclude the first round of each order from warm
statistics, no trimming. Admission 2158 MiB, minimum 2152 MiB free.
Times in ms. Savings are within-round A minus B, not differences of medians.

| Order / retained | First A / B | Warm median A / B | Median saving | Mean saving | B wins |
| --- | ---: | ---: | ---: | ---: | ---: |
| Forward / 1 | 25.5229 / 28.0782 | 25.4772 / 24.7820 | 0.6840 | 0.6333 | 14/16 |
| Forward / 2 | 24.9943 / 24.2586 | 24.9274 / 24.3074 | 0.6204 | 0.6302 | 16/16 |
| Reverse / 1 | 28.7281 / 28.0783 | 27.85865 / 25.53825 | 0.84165 | 1.3154 | 15/16 |
| Reverse / 2 | 27.9039 / 27.4077 | 25.0427 / 24.3796 | 0.6985 | 0.9207 | 16/16 |

| Reference ms/ID | Forward A → B | Reverse A → B |
| --- | ---: | ---: |
| Code, median prices | 16.1876 → 15.8911 | 16.9057 → 16.1544 |
| Prose, median prices | 20.3452 → 19.9232 | 21.5003 → 20.3511 |
| Code, mean prices | 16.2696 → 15.9884 | 16.7866 → 16.2684 |
| Prose, mean prices | 20.3950 → 19.9985 | 21.2797 → 20.5278 |

Keep B for synthetic screening. Code fits the 16.667 ms budget with
only 0.51–0.78 ms/ID spare at median prices. Prose still exceeds it.
The reverse retain-one median gap overstates the typical paired saving.
Repeated synthetic weight banks and independent activations omit real
dependencies, drafting, sampling and service costs. No target acceptance,
live speed or near-full context result. Both runs began and ended unloaded
with the same watchdog digest. No deployment.

## Comparison contract

Use `scripts/benchmarks/reprice_frozen.py` with the `.lengths` from
`8c91b3c`, `.widths` from `caeb99f` and the run's `results.json`.
Each visited start consumes the smaller of its frozen width and
document-bounded advance. Reconstructed histograms match the originals:
216062 paired steps on code, 186235 on prose. Charge each arm its own
paired medians and the same order's shared serial (eight passes divided
by eight) and width-eight medians. Divide by 485691 or 297053 reference
IDs. No re-selection or fitting. Independently check from raw timings
and the original saved counts.

The private fixture uses CUDA 12.4 compute_61 PTX on the GTX 1660 Ti.
Only the paired attention branch differs in the timed step from
`170947_mixed-width`. Timing spans host dispatch through stream sync;
NaN fills, readback and comparisons are outside it. Byte checks cover
all projection chunks, recurrent outputs and states, retained replay
when applicable and attention against the serial fixture. In each run
the eight saved first-layer pair arrays (32768 bytes each) match the
serial slice, SHA-256
`4a14a78305ee149f502ea7588ec78d3dfd30685942b9f4a9130004dcdefe8d9a`.

Private receipts (2026-12-11), SHA-256:

- Grouped results: `9a501bfc113956785d1aeaa3e25d01a58bb67b7bd3cd5a5636ca09841eca9b34`
- Grouped CUDA: `de750d70f70c28cc050d578d2fee8efef2ef0fc9c08b5581d8a84ef2a55e9573`
- Interleaved results: `3f1aa1ca51f7cfb698cfd7a8d78c5afac81877fd8cd46f33b278265075ac7db0`
- Interleaved CUDA: `d1c28ba787afa4019c6c1b47d02c0b76d3568bc8871898a2da19d76d1abae0cd`

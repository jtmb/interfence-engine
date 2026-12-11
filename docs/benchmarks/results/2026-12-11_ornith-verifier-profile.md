# Four-row Q4 and four-component Q8 verifier screen

GTX 1660 Ti, `mxjhnyag-gh-igg3wy`. The corrected synthetic candidate
reduced full-width warm latency by **7.00% in both orders** against its
same-process control. It generated no tokens.

## Profile and changes

Use the combined fixture from `4dbc9fd` (249 projection groups, eight
131072-position synthetic attention layers, 24 recurrent captures).
At retained length eight, five extra runs in each order recorded 298
CUDA events per run on the same stream. Interval sums include launch
gaps, quantization with projections, and packing and capture with GDN.
These are stage medians in ms, not isolated kernel times. The initial
profile and final candidate ran in different processes; use the matched
wall times below to judge improvement.

| Stage | Initial 162000 forward / reverse | Final 163101 forward / reverse |
| --- | ---: | ---: |
| Q4_K | 47.594 / 47.521 | 44.107 / 43.830 |
| Q6_K except output | 12.502 / 12.210 | 11.205 / 11.158 |
| Chunked Q6_K output | 8.789 / 10.074 | 8.656 / 8.654 |
| Q8 key scores | 27.267 / 24.929 | 24.254 / 24.236 |
| Q8 value accumulation | 33.774 / 35.235 | 25.142 / 25.106 |
| Combine | 0.057 / 0.060 | 0.056 / 0.055 |
| GDN group | 1.043 / 1.038 | 1.032 / 1.032 |

Both headers are benchmark-only. For eight-column Q4_K after the usual
Q8_1 quantizer, `scripts/benchmarks/q4_activation_reuse.cuh` prepares
K aligned slices with two packed words, their integer sum and scale.
Launch `prepare` with K/128 blocks of 128 threads and `project<K>` with
rows/4 blocks of (32,4), K in {4096,12288}, rows divisible by four.
Reserve 192 KiB once. Four rows share activation loads, retaining the
serial order of block sums, then warps, then the XOR reduction.

Include `scripts/benchmarks/q8_compact_values.cuh` in the fixed attention
namespace from `db61b47`. Replace the value launch with `compact_values`
on (2,3,16) blocks of (32,4), same arguments. Each lane accumulates
four components instead of two, halving repeated normalization across
slices. Only slice zero writes metadata. Keep the three splits, 64 MiB
score workspace, first-term rounding and split combine.

## Bounded trials

Private run IDs `2026-12-11_HHMMSS_combined`. First / median of nine
warm calls (ms) for the full eight-position step. A is the original
combined batch path in the same executable; B is the experiment.
Forward A then B, reverse B then A. Host clock through stream sync,
excluding setup and validation. Extra event runs follow each B before
the next position. No independent cold starts. Only 163101 clears the
predeclared >5% reduction in both orders with valid single-writer code.

| Run | Forward A | Forward B | Reverse B | Reverse A |
| --- | ---: | ---: | ---: | ---: |
| 162220 two-row packed | 130.879 / 131.757 | 135.1979 / 137.0408 | 135.5722 / 136.9789 | 130.726 / 131.989 |
| 162414 value unroll 8 only | 129.828 / 132.113 | 138.5863 / 138.7038 | 138.8745 / 139.4020 | 130.787 / 131.765 |
| 162551 contiguous slices, paired reduction | 120.783 / 122.507 | 121.6429 / 123.3510 | 121.8757 / 123.5247 | 120.853 / 122.621 |
| 162725 four rows | 120.744 / 122.293 | 118.4190 / 120.7422 | 118.8514 / 120.7633 | 120.713 / 122.413 |
| 162903 plus four components, rejected | 121.216 / 122.371 | 112.2580 / 113.8549 | 112.1231 / 113.9105 | 121.072 / 122.325 |
| 163101 corrected | 119.584 / 121.696 | 110.8042 / 113.1717 | 112.2294 / 113.4236 | 120.632 / 121.964 |

Reject 162903 despite matching bytes: the generated prototype let both
slices write the same metadata for head zero. The corrected run uses
the explicit header and also checks timed full-width projections and
attention before profiling. Both headers match the final compiled input.

| 163101 retained length | Forward first / warm | Reverse first / warm |
| --- | ---: | ---: |
| Eight serial passes | 515.9151 / 387.5221 | 388.2700 / 389.3194 |
| 1 | 112.4321 / 113.6949 | 113.0820 / 114.2476 |
| 2 | 111.2554 / 113.6304 | 112.7809 / 114.3753 |
| 3 | 112.0049 / 113.4994 | 112.4566 / 114.0968 |
| 4 | 111.7365 / 113.6844 | 113.2326 / 114.2967 |
| 5 | 111.9533 / 113.6474 | 112.7936 / 114.1977 |
| 6 | 112.1882 / 113.8644 | 113.0041 / 114.0535 |
| 7 | 112.3768 / 113.8697 | 111.8720 / 114.0573 |
| 8 | 110.8042 / 113.1717 | 112.2294 / 113.4236 |

All 144 retained attention arrays matched saved serial bytes. Projection,
GDN score/state and partial replay comparisons passed; all 18 fingerprint
sets matched the mixed screen. Free device memory at admission was
2156 MiB, not peak headroom. Controller unloaded before and after,
watchdog marker hash unchanged.

At 60 tok/s, eight useful positions leave 20.16 / 19.91 ms; seven leave
2.80 / 2.61 ms. With one guaranteed token and seven proposals of constant
conditional acceptance p, weight length n by p^(n-1) times (1-p) for
n<8 and p^7 for n=8. Equating expected time to expected tokens / 60
requires 95.29 / 95.38% with zero extra cost or 97.74 / 97.81% with
10 ms extra. No proposal acceptance was measured. The repeated synthetic
weights, fixed queries and disconnected layers omit real placement,
drafting, sampling, convolution and request overhead. No model, recall,
quality, live memory or deployment qualification follows.

163101 SHA-256 receipts:

- `results.json`: `6a2b642c095df6fc62b8d8c23a168f3630231fa9558b562d930d2e2febc4c24e`
- `raw.txt`: `ff0b1933708acbf07d403030efa3d512769f40f51ca33d4a3a86efc538480da3`
- `same_width_fixture.cu`: `5e9452b02eb933409be01791b643007931bcb255de89a49555ada4368e788954`
- `control-0.txt`: `4fae4dbfb75d582c28aedb3d3f5fd2f90d8c978b903a72795a2585998a76fc6b`
- `control-1.txt`: `e3a49bca51794984040ab6e3c88c55727d7b661bb14ac166fc16e4c37710643e`

# Single-token reads from the tiled Q6_K bank

`mxjlqfqr-t0-gdllt3`, private run `2026-12-11_181415_q6-single`.
The width-one tiled kernel beat serial MMVQ in both directions and all
32 warm comparisons. Keep for synthetic testing alongside width two.

## Matched design

Use `q6_single.generate` on the pinned `180956_q6-inplace` CUDA fixture
with the same manifest and dense MMVQ include, CUDA 12.4 compute_61 PTX
on GTX 1660 Ti. Retain two rows and four warps, reducing only the input
column loop and storage to one. Use the same Q8_1 activation quantizer
as width-one MMVQ. All 33 synthetic matrices reside in one allocation.

First produce separate serial oracles for the two inputs (294.8142 and
126.5966 ms). Then run 17 rounds of original M, convert, tiled T, tiled T,
restore, original M. The first two calls use one input, the second two
the other, swapping input order each round. Conversion between arms is
for comparison only. Projection timing includes dispatch, activation
quantization and stream sync, excludes conversion, poisoning and checks.
Exclude the first round from warm medians. First-use values are ordered,
not independent cold starts.

| Comparison | First M / T ms | Warm M / T ms | T wins | Reduction |
| --- | ---: | ---: | ---: | ---: |
| M then T | 93.1170 / 7.3455 | 7.31280 / 7.12345 | 16/16 | 2.59% |
| T then M | 9.7804 / 7.1746 | 7.32015 / 7.12050 | 16/16 | 2.73% |
| Pooled | | 7.31300 / 7.12190 | 32/32 | 2.61% |

Warm M / T medians by input were 7.31255 / 7.13135 and 7.32015 /
7.11945 ms. Maximum warm times were 9.7854 / 7.2010 ms. First forward
conversion took 82.8223 ms and first inverse 22.0908 ms. With 0.1911 ms
saved per single-token Q6_K pass, converting for each pass would lose.

## Checks

All 68 measured calls including warmup matched the corresponding fresh
serial oracle byte for byte, each 416,256 finite floats. Interleaving
the two saved oracles by chunk reproduced the `a2dbfa8` serial array
exactly; inputs produced distinct outputs in every one of 40 chunks.
Three full 1,839,022,080-byte comparisons passed (converted, restored,
final restored). Free GPU memory was 5132 MiB before allocation, 3378
after, 3370 minimum sampled against a 1024 floor, 5124 after release.
Generated source reproduced as text. Controller unloaded at both
boundaries with 131072 configuration and unchanged watchdog digest.

Synthetic Q6_K projections only. No prefill compatibility, full-model
memory, live latency, quality or committed throughput result.

SHA-256:

- Results `0bd3dac43baec54e4dd0d361dd20b2297e6947228d49441947cffba9eeea7e62`
- CUDA `b0e6121ae25c74e87449d6fb793a8dffe6d0d1271a4b46a990bb8692894e01a5`
- Input 0 output `24c8844d14dd3b5ec551ef1949f1c9a2dcf836e3d1564606ea74417fe9a31c64`
- Input 1 output `11972d323ffddf028d9872484488439a3400148a9d8d76b13af96d08366abce3`

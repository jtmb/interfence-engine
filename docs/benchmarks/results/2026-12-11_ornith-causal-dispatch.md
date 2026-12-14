# Choosing verification width from preceding hits

`mxjjdkoz-lk-2nrt3u`. Reject the streak rule. It beats serial but loses
to fixed pairs on both reference sets. Even free perfect selection misses
the 16.667 ms/ID target on prose for these proposals and costs.

## Matched synthetic costs

One GTX 1660 Ti process, one stream, same seeded inputs, 8192 active KV
positions with 131072 capacity. Combine the `65e443d` pair and `f2700eb`
eight-wide paths, using the first two causal queries of the eight for
pairs. Use the same quantized weight banks, activation prefixes, 249
projections, 24 recurrent and eight attention layers and initial states.
Keep input capture on both speculative paths, replay on partial retention.
Serial executes eight single passes. Measure host dispatch through stream
synchronization, excluding poisoning, readback and checks.

Forward order as below, then reversed. Each cell: first / median of next
nine, ms per step. Only the first serial call is process-first.

| Width / retained | Forward | Reverse |
| --- | ---: | ---: |
| Serial x8 | 301.1465 / 191.5618 | 190.9387 / 192.8697 |
| 2 / 1 | 25.6041 / 27.1595 | 25.9295 / 27.1554 |
| 2 / 2 | 24.9229 / 26.6327 | 25.2782 / 26.8071 |
| 8 / 1 | 63.7543 / 64.4608 | 62.6345 / 64.5162 |
| 8 / 2 | 62.9082 / 64.1921 | 63.2285 / 64.5017 |
| 8 / 3 | 62.4665 / 64.6217 | 63.1068 / 64.5536 |
| 8 / 4 | 63.5467 / 64.3980 | 62.6523 / 64.5776 |
| 8 / 5 | 63.3179 / 64.5758 | 63.2029 / 64.6921 |
| 8 / 6 | 63.2000 / 64.7226 | 62.5787 / 64.7401 |
| 8 / 7 | 63.3325 / 64.7743 | 63.5673 / 64.7635 |
| 8 / 8 | 62.3036 / 63.9968 | 62.4021 / 64.1122 |

First and last trials of each position (44 of 220) passed finite and
byte checks for projection chunks, GDN scores and final state against
serial, attention against pinned outputs, and replay scores and states
where applicable. Admission 2158 MiB free, sampled minimum 2152 MiB,
floor 1024 MiB. Boundary health unloaded, guard digest unchanged.

## History-only replay

Run `scripts/benchmarks/causal_dispatch.py` with the `code.lengths` or
`prose.lengths` from `8c91b3c` and this run's `results.json`. No fitting.
Start each document at zero hits. Choose serial after zero, two after
one to three, eight after four or more consecutive first-ID matches.
Only then read the advance at the current start, capped by width. Update
from shadow first predictions at each newly committed ID, resetting on
a miss. A recorded advance above one means a first hit. A final ID can
be censored to one, but no subsequent decision uses it. Neither future
lengths nor remaining document size inform the choice.

Charge each step its order's retained median, serial median divided by
eight. Divide by all reference IDs. The ideal recurrence allows every
shorter advance, even discarding matches, with free future knowledge.

| ms/ID forward / reverse | Code (485691) | Prose (297053) |
| --- | ---: | ---: |
| Serial | 23.9452 / 24.1087 | 23.9452 / 24.1087 |
| Fixed pair | 18.0852 / 18.1409 | 21.5226 / 21.5556 |
| Fixed eight | 30.5402 / 30.5853 | 46.4844 / 46.5501 |
| Streak | 19.6115 / 19.7126 | 22.8511 / 22.9812 |
| Ideal | 15.1333 / 15.2156 | 19.3703 / 19.4972 |

The streak rule sent 218859 code and 213907 prose IDs through serial.
Pairs cost only about 3 ms more than serial on a miss. One full
historical retrieval proposal/update mean per ID adds 0.011698 ms on
code or 0.010222 on prose, giving 19.6232 / 19.7243 and 22.8613 /
22.9914 respectively. This sensitivity is not a timed integrated path.
Independent preceding-four slicing and forward shortest paths reproduced
all 20 cells. Randomized prior-only, reset and tail checks passed on
1000 trajectories. No live acceptance, sampling, quality or speed claim.

Private `2026-12-11_170947_mixed-width`, driver `mixed_width.py` in
`2026-12-11_cuda-matmul-screen`. SHA-256:

- `results.json`: `ff0c79bce31fca3e4ae89dae1bd5abd2d8fe70ec052a9269ac426d74884de398`
- Generated CUDA: `79dde2fb583c0e1d0b5251c355974759533561712c2c39b133f52a1001039f55`
- Inputs: `ee4fb1ba46d60b3be51633eed601c1a9826a5b89a2b73eaecaa467a52956b703`

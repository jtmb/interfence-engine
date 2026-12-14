# Width-eight verification: preserving serial arithmetic

Engine subtask `mxjbzotj-68-fzxoew`, evidence `mxjgf0ri-c9-pjr67k`.
The same-width screen compared two batch kernels. The relevant
reference for a greedy decoder is instead eight single-column calls.
On the GTX 1660 Ti, the compute_61 PTX generic MMVQ table uses four
warps at width one and two at width eight. In a private fixture only,
we restored four warps for the batch to match the serial reduction.
The generic table groups widths 5–8; only 8 was exercised in that group.

Same synthetic data, activation quantization, dimensions, synchronization
and fresh-process procedure as the same-width screen. Each serial sample
queues eight width-one quantize/multiply pairs, then synchronizes once.
Each batch queues one width-eight pair. AB then BA; first call and
median of 31 subsequent calls, in ms. No graph capture or model load.

| Type | Order | First serial / four-warp batch | Warm serial / four-warp batch | Serial time / batch time |
| --- | --- | ---: | ---: | ---: |
| Q4_K | AB | 303.09 / 303.53 | 1.1344 / 0.4714 | 2.406 |
| Q4_K | BA | 309.20 / 307.90 | 1.1336 / 0.4707 | 2.408 |
| Q6_K | AB | 318.57 / 322.45 | 4.6372 / 1.4181 | 3.270 |
| Q6_K | BA | 327.02 / 348.28 | 4.6390 / 1.4240 | 3.258 |

Bitwise mismatches relative to serial, identical counts in both orders:

| Type | Floats per order | Earlier two-warp MMVQ | Earlier MMQ | Four-warp MMVQ |
| --- | ---: | ---: | ---: | ---: |
| Q4_K | 98,304 | 67,770 | 98,303 | 0 |
| Q6_K | 262,144 | 179,531 | 262,107 | 0 |

Earlier arrays came from `2026-12-11_153449_same-width-mmvq-mmq`.
Input fingerprints and CPU reference bytes matched. Many bit changes
were small: two-warp normalized RMS error against serial was about
1.04e-7 for Q4_K and 1.03e-7 for Q6_K.

## Second screen: rows per block

Keep four warps. A is the previous two-row executable; B uses one
row. Both match the retained serial arrays exactly. Reject one row:
it missed the required 5% warm reduction in both orders for both types,
despite lower first-call times.

| Type | Order | First two / one | Warm two / one |
| --- | --- | ---: | ---: |
| Q4_K | AB | 303.44 / 269.53 | 0.4708 / 0.7399 |
| Q4_K | BA | 310.03 / 244.52 | 0.4707 / 0.7690 |
| Q6_K | AB | 303.53 / 256.81 | 1.4407 / 2.2988 |
| Q6_K | BA | 415.12 / 249.42 | 1.4376 / 2.3278 |

Retain four warps and two rows as a **synthetic exactness reference**.
The ratios assume all eight columns are useful. They exclude proposal,
attention, recurrent rollback and sampling costs. Even the Q4_K ratio
leaves little slack against the required 60 / 26.435 = 2.270 whole-model
speedup. Neither model-level equality nor a throughput gain is established.
No installed change. Both runs recorded unloaded 131072 controller
state before and after and the same preserved admission marker hash.

Private `results.json` SHA-256 receipts:

- `2026-12-11_154153_serial-four-warp`: `c8625be47740dff5d33a8ec82eabf8f6a4aaa99281ba7323d7198886fb6f3ba9`
- `2026-12-11_154318_four-warp-rows`: `2119e4fb4f02a06874d84e5a08fbaf1f9f82d6b4f50b8cd849c104ecc3953af1`

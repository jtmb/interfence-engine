# CUDA graphs for paired verification

`mxjki7gm-pk-5k9v5i`. Reject both variants. Each won most adjacent
comparisons but failed the predeclared requirement of a lower warm
median at **both** retained lengths in **both** orders. Neither reaches
16.667 ms per reference ID on the frozen paired trajectories.

## Method

`scripts/benchmarks/paired_graph_fixture.py` generates CUDA from the
hash-pinned private `172111_interleaved-kv/same_width_fixture.cu` of
`af91823`. Use the same build, seed, serial arithmetic, Q8 two-column
attention, 8192 active KV positions and 131072 capacity. A is direct
launch. B captures a complete pair with no knowledge of retention.
Synchronize both arms after verification, then only on a miss enqueue
and synchronize a separate one-position replay across 24 GDN layers.
The retention decision itself is scripted, not timed sampling.

- `173945_graph-pair`: B captures exactly the direct operations.
- `174131_graph-pack`: `direct_pack=True` additionally sends packed
  inputs straight to each layer's saved slice and reads them there.
  This removes 24 device copies from B. A still uses a temporary.
  Do not compare absolute times across these separate processes.

One serial eight-pass reference first, then capture and instantiate.
In each order run 25 rounds: A1, B1, A2, B2 forward, then reverse
that sequence for the second order. Time host dispatch through final
stream synchronization. Poisoning and readback are outside timing.
Exclude only round one of each order from warm statistics. `reuse`
in these private receipts denotes graph use, not attention width.

| Variant | Serial x8 first ms | Verify / rollback nodes | Setup ms | Free MiB admission / sampled min |
| --- | ---: | ---: | ---: | ---: |
| Graph | 373.9008 | 600 / 24 | 6.5385 | 2158 / 2146 |
| Graph + pack | 284.4480 | 576 / 24 | 2.8062 | 2158 / 2148 |

All 400 paired calls matched serial projection chunks, recurrent scores,
full states and pinned attention bytes. All 200 misses also matched
retained scores and states. The 16 saved first-layer slices matched
the serial slice hash in `af91823`. Both runs recorded 201 free-memory
samples above the 1024 MiB floor. Controller unloaded and watchdog
digest unchanged before and after. No production changes.

## Results

Milliseconds per step. Delta is median of within-round A minus B,
not the difference of the two medians.

| Variant / order / kept | First A / B | Warm A / B | Delta | B wins |
| --- | ---: | ---: | ---: | ---: |
| Graph F1 | 25.0049 / 24.2533 | 29.6314 / 28.6155 | 0.63315 | 21/24 |
| Graph F2 | 24.4007 / 23.9279 | 28.96165 / 28.38585 | 0.5687 | 19/24 |
| Graph R1 | 32.1801 / 31.8171 | 31.36735 / 31.48185 | 0.69115 | 20/24 |
| Graph R2 | 32.8727 / 32.7926 | 31.65685 / 30.9716 | 0.7542 | 24/24 |
| Pack F1 | 24.7125 / 24.2692 | 35.1238 / 34.20425 | 0.8189 | 20/24 |
| Pack F2 | 24.5229 / 23.8587 | 34.4507 / 33.69285 | 0.67515 | 22/24 |
| Pack R1 | 35.1874 / 32.9596 | 31.93475 / 33.21045 | 0.7638 | 20/24 |
| Pack R2 | 28.5101 / 27.8369 | 33.4004 / 32.2033 | 0.6873 | 23/24 |

Weight warm medians by `b5ba3ec` backoff misses and full pairs,
then divide by reference IDs. Excludes draft and setup costs.

| ms/ID | Code A → B | Prose A → B |
| --- | ---: | ---: |
| Graph forward | 19.3389 → 18.8175 | 23.2193 → 22.5115 |
| Graph reverse | 20.8110 → 20.6149 | 24.7909 → 24.7119 |
| Pack forward | 22.9645 → 22.4122 | 27.5487 → 26.8580 |
| Pack reverse | 21.5852 → 21.5876 | 25.4871 → 25.9696 |

The synthetic graph reuses fixed addresses and shapes. This does not
measure changing sequence lengths, actual target acceptance, dynamic
graph updates, live service latency or near-full-context recall.

Private 2026-12-11 SHA-256 receipts:

- Graph results `7555215d4ccb4371d71bd0c7de32e5008d6590294fe4b4ad197a0714e071dd46`
- Graph CUDA `a2c1bb4cea5e0796f6fb529a6899f677f11511104f765cd1f44dd0b45628b6d4`
- Pack results `e85536ac7836d91295097722791f6b0d698df6a41f1d6adfcf30a656bab1bb5c`
- Pack CUDA `ed04a0345cb52acb1b49bc5ea4b0685ebb3d493d098b69a54c8b3f73a8c3d829`

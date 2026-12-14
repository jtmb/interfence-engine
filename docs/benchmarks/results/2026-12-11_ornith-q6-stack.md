# Aligned Q6_K with paired attention and recurrent rollback

`mxjlafw6-rw-8de3tc`, private run `2026-12-11_180151_q6-stack`.
Retain for synthetic development. All four warm medians improved against
the concurrent control. Neither frozen workload meets 16.667 ms per ID.

## Protocol

`paired_q6_stack.generate` takes the pinned `172111_interleaved-kv`
CUDA source with the `1af11fd` synchronization boundaries and replaces
graph capture and replay with direct launches. Build as in `1af11fd`
(CUDA 12.4 compute_61 PTX, GTX 1660 Ti). Both paths use paired Q8
attention at 8192 active positions with 131072 capacity, original Q4_K
MMVQ, 24 recurrent layers and the same retained-input copies. Only C
uses the `3824dda` aligned projector for all 40 Q6_K chunks, including
the eight output chunks. M uses paired MMVQ. The inherited `reuse` bit
in the receipt denotes C, not an attention change.

One serial eight-column reference (301.6969 ms, not a paired timing
control), then 25 rounds of M1 C1 M2 C2 and 25 in reverse. Both paths
synchronize after verification. Retain-one additionally replays one
position from original state and synchronizes again. Wall time excludes
poisoning, readback, validation and bank conversion. First in order /
median of remaining 24 in ms; wins compare the same warm round.

| Order | Retain | M | C | C wins | Median reduction |
| --- | ---: | ---: | ---: | ---: | ---: |
| Forward | 1 | 25.1629 / 32.43245 | 24.8160 / 29.49945 | 24 | 9.04% |
| Forward | 2 | 24.4363 / 32.00625 | 23.9222 / 29.02975 | 23 | 9.30% |
| Reverse | 1 | 36.5400 / 33.94705 | 28.8629 / 30.64615 | 23 | 9.72% |
| Reverse | 2 | 30.9514 / 33.41885 | 28.2919 / 30.16855 | 24 | 9.73% |

Absolute timings drifted markedly. The larger relative gain here than
in the isolated projection run does not establish a cause or a speedup
against historical runs. One extra 105 MiB repeated bank took 3.4593 ms
to convert after allocation. Free memory was 2158 MiB before allocation,
2054 after and at least 2048 across 201 samples (1024 floor). Both
layouts were resident. Real weight conversion and fit remain untested.

## Correctness and budget

All 200 paired calls checked 256 projection chunks, eight attention
outputs against the pinned reference, and all recurrent scores and end
states against serial bytes. All 100 retain-one calls also matched the
first serial scores and state after replay. The eight saved first-layer
attention files matched their `172111` counterparts. Generated source
reproduced as text. Both controller snapshots were unloaded at 131072
and the watchdog digest remained unchanged.

For the frozen `b5ba3ec` trajectories charge
`((steps-full)*retain1 + full*retain2 + steps*draft)/(steps+full)`.
Code uses 320714 steps, 164977 full, 0.10936 ms draft; prose uses
234193, 62860, 0.06038 ms. Modeled ms per reference ID:

| Workload | Forward M / C | Reverse M / C |
| --- | ---: | ---: |
| Code | 21.3434 / 19.3919 | 22.3089 / 20.1464 |
| Prose | 25.5268 / 23.2052 | 26.6993 / 24.1076 |

Seeded repeated weights and KV banks omit actual layer dependencies,
sampling and service overhead. These are not sampled Ornith acceptance,
live decode, Pelican output or near-filled context evidence.

SHA-256:

- Results `5f8bb95412ab619bddb2fb6514c0b6b9d3ffdbc717ae7bb4606750df71a36db2`
- CUDA `481209e22f718a1715c33a7a0fd7f390d1aa7af6cd73396ca12caebf0fd856c3`
- Regenerable inputs `ee4fb1ba46d60b3be51633eed601c1a9826a5b89a2b73eaecaa467a52956b703`
- Saved attention `4a14a78305ee149f502ea7588ec78d3dfd30685942b9f4a9130004dcdefe8d9a`

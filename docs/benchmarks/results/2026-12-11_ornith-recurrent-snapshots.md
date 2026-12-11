# GTX 1660 Ti: eight-token recurrent snapshot screen

Subtask `mxjgi1e3-cp-ohvmx1`. The installed MMQ CUDA library ran
synthetic `ggml_gated_delta_net` graphs directly, without model loading.
The Ornith header gives state width 128, 16 groups, inner size 4096,
and rank 32. Use one sequence, 16 query/key heads and 32 value heads,
scalar gates and beta, nonzero F32 initial state and seed 20261211.

Chain eight one-token calls as the reference, transferring each final
state to the next call. For identical input, compare an eight-token
graph returning just the final state (A) with one returning all eight
states, newest first (B). Each fresh graph gets a first call then
31 warm calls; time host graph compute through synchronization.
Exclude input setup and output readback. The serial reference ran
first in the same process, so these first calls are not cold starts.

| Order | First A / B (ms) | Warm median A / B (ms) | Added warm time (ms) |
| --- | ---: | ---: | ---: |
| AB | 0.0784 / 0.3409 | 0.0492 / 0.1516 | 0.1024 |
| BA | 0.0790 / 0.1326 | 0.0492 / 0.1043 | 0.0551 |

First and final results were byte-identical within each graph. In both
orders all 32,768 score floats matched serial bit for bit, as did all
524,288 final-state floats for A and 4,194,304 snapshot floats for B.
The order effect is substantial; do not select the faster position.

One state occupies 32 × 128 × 128 × 4 bytes = 2 MiB. Retaining seven
extra states for 24 recurrent layers would add **336 MiB** before
convolution state or scratch. This exceeds the low end of the previously
observed 216–387 MiB dedicated headroom. The single-layer experiment
does not measure allocator residency, state restoration or full rollback.

Follow-up: retain the GDN inputs instead and replay only the committed
prefix from a preserved starting state. The raw eight-token inputs alone
would take 24 × 8 × (2 × 16 × 128 + 32 × 128 + 64) × 4 bytes = 6.046875
MiB. That excludes the starting state, convolution history and integration
cost. No change to the backend or admission policy is qualified.

## Prefix replay

Recreate the same inputs and initial state. Run each partial prefix
with just a final state, ascending then descending, same timing protocol.
All 14 score arrays and final states exactly matched the serial reference.
Each final state also matched slot `8 - length` of the eight-state AB graph.

| Length | First ascending / descending (ms) | Warm ascending / descending (ms) |
| ---: | ---: | ---: |
| 1 | 1.8119 / 0.0901 | 0.0302 / 0.4282 |
| 2 | 0.0601 / 0.0626 | 0.0323 / 0.0325 |
| 3 | 0.0638 / 0.0836 | 0.0347 / 0.0445 |
| 4 | 0.1189 / 0.0782 | 0.0644 / 0.0445 |
| 5 | 0.0697 / 0.0689 | 0.0395 / 0.0396 |
| 6 | 0.1031 / 0.0917 | 0.0695 / 0.0507 |
| 7 | 0.0751 / 0.0772 | 0.0459 / 0.0461 |

Descending length one slowed substantially: every warm call from
the eighth onward exceeded 0.4 ms. Cause unknown. Replay is an
exact candidate on this fixture, not a consistent timing win.
Inputs were set before timing; retaining and restoring them in the
engine was not tested. Private `2026-12-11_154805_gdn-prefix`
`results.json` SHA-256:
`40266e2f9341bb21a17de64ca4ca4d626449bfc49cbf2d4a43cc2e76e4b33b16`.

Private run `2026-12-11_154719_gdn`, controller unloaded at 131072
before and after, matching stop hashes. SHA-256:

- `results.json`: `9ee5e579bdc4e29d1fcbbdbf2775bdec7b1d9a330f2f2b08b5ac6af1a31c3aca`
- `gdn_probe.py`: `ae4a73f3e95f8b81f8ce6d119546c3ff2ca30ab6b6be7bb92f93b8a79d0db413`

## Retained inputs across 24 layers

`mxjgmzmh-d7-wbh8e5`: one graph copies all five eight-token tensors
for each of 24 independent GDN instances into GPU buffers. A second
graph reads prefix views of those buffers, runs GDN from separately
preserved initial states and copies 48 MiB of final states to destination
tensors. Each graph is timed separately. Each iteration includes
`ggml_backend_graph_compute`, which synchronizes internally, followed
by the probe's explicit `ggml_backend_synchronize` call. Allocation
and host transfers are outside the timed interval. This tests storage
and replay, not the transformer stack, convolution or KV rollback.
The fixture allocates separate source, capture, initial, output and
destination storage; 6.047 MiB describes only the retained inputs.

Alternate the sign of V and the initial state together across layers.
The recurrence is linear in that pair for fixed Q, K, gate and beta.
After the last warm call, all 336 layer-position score arrays and copied
states matched the corresponding signed serial reference bytes in the
probe. Only timings and passed-layer counts were retained for this run.

First / median of 31 warm calls, ms per 24 instances:

| Prefix | Ascending capture | Ascending replay | Descending capture | Descending replay |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 2.2895 / 0.3402 | 3.2273 / 0.8551 | 0.9232 / 0.2738 | 0.9384 / 0.8509 |
| 2 | 0.9952 / 0.3439 | 1.0317 / 0.8970 | 0.9803 / 0.2951 | 1.0220 / 0.8676 |
| 3 | 0.9719 / 0.3239 | 1.1127 / 0.9509 | 1.2605 / 0.8234 | 6.7378 / 6.5647 |
| 4 | 0.8967 / 0.3280 | 1.1535 / 1.0096 | 1.0086 / 0.3650 | 1.5343 / 1.0361 |
| 5 | 0.9016 / 0.3152 | 1.2467 / 1.0844 | 0.9728 / 0.3312 | 1.1905 / 1.0879 |
| 6 | 0.8996 / 0.3250 | 1.2568 / 1.1633 | 3.8345 / 0.4702 | 1.4242 / 1.1846 |
| 7 | 0.9444 / 0.3289 | 1.3714 / 1.2308 | 0.9315 / 0.3270 | 1.3711 / 1.2283 |

The length-one slowdown did not recur in this layout. Descending
length three instead showed 20 warm replays above 6.5 ms, one at
4.0578 ms, then ten below 0.91 ms. Keep the slow position. There is
no causal attribution without synchronized hardware telemetry.
The guard hash matched before and after. No live speed conclusion.

Private `2026-12-11_155013_gdn-stack/results.json` SHA-256:
`acea75bfd75f514c3176f5e8e27cb636e5d59731379bbf87bbb1c6b20ce79311`.
`gdn_stack.py` SHA-256:
`278405b20a2d10a30521cfc1ded51e0714c3579707be8e92b9380a889853ffc9`.

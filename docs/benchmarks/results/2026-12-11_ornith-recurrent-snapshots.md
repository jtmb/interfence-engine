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

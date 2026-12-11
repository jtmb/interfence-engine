# Combined long-context verifier fixture

`mxjhghdk-fx-flu5kh`, GTX 1660 Ti. The width-eight no-rejection
medians were **130.9146 and 130.8575 ms**, about 10 ms above the
previous illustrative sums of 120.6520 and 120.7931 ms. At eight
committed tokens, only 2.42–2.48 ms would remain for all omitted work
at 60 tok/s. The fixture generated no tokens.

## Scope and controls

Combine the synthetic projection and recurrent fixture from `8f328fb`
with the Q8 attention kernels from `db61b47` on one CUDA stream. Insert
attention at the eight non-recurrent 8,192-row projections. Each has
separate K and V storage, with identical seeded contents (2,176 MiB
total). The queries and masks are the fixed 131,072-position fixture;
they do not depend on the projection outputs. Reuse 64 MiB of score
scratch. The serial arm runs one query per layer per token, the batch
arm scores all eight together. Synchronize the stream once at step end.
Include input retention and GDN replay for partial lengths as in the
mixed screen. Exclude setup, readback and validation.

`2026-12-11_161431_combined` stopped before timing because the free
device memory check after allocation required at least 1 GiB. In
`2026-12-11_161527_combined`, reduce the **synthetic** repeated Q6_K
bank from 248,320 rows to 32,768. Compute every output row in eight
chunks, re-quantizing activations per chunk. Reassemble on host for
validation only. CUDA reported 2,156 MiB free at the same check, not a
peak-memory measurement. This changes launch and caching behavior;
the difference from the separate screens cannot be attributed solely
to combining the kernels. Neither run loaded any model weights.

## Measurements

One process, serial then 1–8 then 8–1 and serial. First call / median
of nine subsequent calls in ms; only the initial serial call sees
process first use.

| Retained length | Forward | Reverse |
| --- | ---: | ---: |
| Eight serial passes | 516.4613 / 414.7581 | 415.5630 / 417.6449 |
| 1 | 129.5966 / 131.5152 | 130.8056 / 131.9813 |
| 2 | 131.0723 / 131.4798 | 130.3695 / 131.8803 |
| 3 | 131.2596 / 131.2698 | 130.3184 / 131.7587 |
| 4 | 130.9102 / 130.8461 | 131.0558 / 131.8058 |
| 5 | 129.3794 / 131.6185 | 129.4191 / 131.4833 |
| 6 | 130.6546 / 131.6687 | 130.3141 / 131.7850 |
| 7 | 128.9852 / 131.6148 | 131.4591 / 132.1311 |
| 8 | 129.4309 / 130.9146 | 129.4883 / 130.8575 |

All 144 retained attention arrays matched the serial reference bytes.
The executable checked final-iteration projection outputs, GDN scores,
states and partial replay against serial. All 18 sets of fingerprints
matched the earlier mixed run. The controller was unloaded at 131072
before and after, and the admission marker hash was unchanged.

The 3.168× / 3.192× synthetic ratios assume all eight positions are
useful. Even seven would miss the per-step budget in both orders.
Drafting, sampling, convolution, normalization, real layer dependencies,
memory placement and service costs are missing. Do not infer actual
model speed, recall or no-regression qualification from this screen.

Private successful run SHA-256 receipts:

- `raw.txt`: `93b290ceb5ab4c29925c12c8c41ab0274c37bc8a66d0fbcf145a4afa6b4e6b24`
- `results.json`: `76017f841ff440973ad1d053d4c3ca80c5409ab9a8d35746fb4e1d8a65eb0b0e`
- `same_width_fixture.cu`: `5562e68a694a1e51a2e4d5390cbffed6976e8efc2abec36c993abfa138c9ad95`

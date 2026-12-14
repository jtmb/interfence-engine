# Two-column projection screen on GTX 1660 Ti

`mxjj3qis-ki-3roypz`. The width-two CUDA path passes the **projection**
screen for the 38.1 ms short-code scenario in `187e8d1`. It does not
establish 60 committed tokens/s. Both paired medians already exceed the
roughly 21 ms short-prose ceiling for that retrieval predictor.

## Matched execution

One process, one stream. A runs the full projection list twice at width
one with distinct activations. B runs it once with both columns. Both
quantize activations to Q8_1 and use dense MMVQ with four warps. Time
from the first host dispatch through stream synchronization, excluding
output poisoning, readback, comparison and memory queries. First call
per arm then 15 warm observations, all in ms:

| Order | Arm | First | Warm median | Warm range | Warm mean |
| --- | --- | ---: | ---: | ---: | ---: |
| AB | A | 241.8457 | 42.5047 | 41.8638–52.0383 | 43.1225 |
| AB | B | 21.8413 | 21.5386 | 21.3730–22.2585 | 21.6618 |
| BA | B | 22.2330 | 21.5743 | 21.3416–22.3395 | 21.7279 |
| BA | A | 41.4402 | 42.5226 | 41.3023–43.6276 | 42.4462 |

Warm median ratios A/B: 1.9734 and 1.9710. Only the first A saw
process-first execution; these first calls cannot establish cold parity.
Admission free space 4984 MiB, minimum sampled after passes 4976 MiB,
with a 1024 MiB floor. Controller unloaded at 131072 before and after;
the protected stop digest stayed `c96fc009…`. No model inference.

The 249 Q4_K/Q6_K projections represent 5,041,766,400 logical weight
bytes per traversal. The 248320-row head uses eight chunks, for 256
dispatches per traversal. Small synthetic banks repeat seeded 256-row
weights. The fixture reuses activations across operations, with no
layer dependencies. Cache behavior and residency differ from real weights.

Every pass started with NaN-filled output. All 64 results were finite
and byte-identical to the first serial result across 3,350,528 floats
(13,402,112 bytes). Independent readback of all four arm-end files
confirmed equality and distinct columns within every chunk.

## Reproduction and limits

Private run `2026-12-11_170205_paired`, driver `pair.py` in the
`2026-12-11_cuda-matmul-screen` directory. Reuse `163417_combined`'s
`ops.inc` and `mmvq-dense.inc`. Concatenate its `same_width_fixture.cu`
lines 1–61, 156–165, 174–219, 550–572 and 587–592 (inclusive) with
`scripts/benchmarks/paired_projection.inc`. Compile via the same
`run_same_width.compile_path` MMVQ path (CUDA 12.4, compute_61 PTX,
vendored quantize.cu), run with the pinned base quantizer DLL and
disabled CUDA disk cache. SHA-256:

- `results.json`: `36011866333d3c4541401f8035bcd0133a035be32c0a1379d9c03f99285b78c2`
- Assembled source: `ba78a3c27e7f74b7a30a0481fe4190d43d335c2386ca3d429ae95a6694110f92`
- Each arm-end array: `d0cdb0dbffa1cf24b02b2107a0d0c546d2f46c9f3f9eefc6eca4dca259f65dce`

The 16.5614 / 16.5257 ms remaining against 38.1 ms depends on an
ideal selector with future knowledge and older synthetic cost tables.
Next measure attention, recurrent capture and one-token rollback alongside
projections, refreshing matched controls. Drafting, normalization,
convolution, sampling, transport, actual target acceptance, memory at
full placement and near-filled recall still need separate evidence.

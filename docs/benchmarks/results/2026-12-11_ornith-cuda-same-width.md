# GTX 1660 Ti: same-width MMVQ versus MMQ

Main card `mxjbuvyu-61-amg4og`; experiment `mxjfwyt9-bo-1ucls4`.
This isolates two dense CUDA matrix paths after the earlier screen
changed width and dispatch together. The comparison uses synthetic
inputs and does not load Ornith or qualify a model result.

## Experimental control

The Windows CUDA 12.4 fixture builds separate executables for the
vendored dense MMVQ and MMQ paths, each targeting `compute_61` PTX.
It calls the two launchers directly, includes the path-specific
activation quantizer, and uses the ordinary DP4A layout with an
eight-column MMQ tile. It makes no edits to the vendored or
installed backend. It uses resident synthetic weights and excludes
graph capture, allocation, host-to-device copies, and recurrent or
attention state from timing.

Each matched comparison uses identical packed Q4_K or Q6_K weights
and identical F32 input, checked by an input fingerprint. The
matrix input size is 4,096, with 12,288 Q4_K rows or 32,768 Q6_K
rows. Compare widths 4 and 8, with one fresh process per arm in
each AB and BA pair. The launcher creates a separate empty CUDA
cache per process. Report the first synchronized call and the
median of the subsequent 31 calls. The first-call times describe
this fixture and its PTX images, not the installed server's
first-response latency.

Compare every first and final GPU output, both paths against each
other, and both paths against a CPU double-accumulation reference
using the same dequantized weights and original F32 activations.
Maximum difference is normalized by the peak absolute reference
output; normalized RMSE uses the reference's RMS magnitude.
A warm time at least 5% lower in both AB and BA is the timing
signal for a useful route. Any numerical difference still needs
exact full-model greedy and production sampling checks.

## Results

All eight paired positions completed. A = MMVQ; B = MMQ. A
positive delta means lower warm time with MMQ relative to MMVQ.

| Quant | Width | Order | First call MMVQ / MMQ (ms) | Warm median MMVQ / MMQ (ms) | MMQ warm time reduction |
| --- | ---: | --- | ---: | ---: | ---: |
| Q4_K | 4 | AB | 439.33 / 433.20 | 0.2509 / 0.3405 | −35.71% |
| Q4_K | 4 | BA | 422.01 / 266.95 | 0.2544 / 0.3581 | −40.76% |
| Q4_K | 8 | AB | 350.26 / 278.93 | 0.4375 / 0.3256 | +25.58% |
| Q4_K | 8 | BA | 350.49 / 402.12 | 0.4789 / 0.3357 | +29.90% |
| Q6_K | 4 | AB | 262.63 / 393.28 | 0.8550 / 1.1685 | −36.67% |
| Q6_K | 4 | BA | 397.92 / 353.40 | 0.8590 / 1.1734 | −36.60% |
| Q6_K | 8 | AB | 420.69 / 386.98 | 1.3642 / 1.1700 | +14.24% |
| Q6_K | 8 | BA | 258.41 / 438.09 | 1.3598 / 1.1738 | +13.68% |

The first-call ranking changed with order in three of the four cases. The
fixture does not show a consistent cold advantage. Each arm
had byte-identical first and final output; the two arms were
not bit-identical. Errors below reproduced in both orders.
The CPU uses unquantized activations; the comparison therefore
includes the two GPU paths' activation quantization error.

| Quant | Width | MMQ vs. MMVQ peak-normalized max | MMQ vs. MMVQ normalized RMSE | CPU-normalized RMSE MMVQ / MMQ |
| --- | ---: | ---: | ---: | ---: |
| Q4_K | 4 | 0.1823% | 0.5007% | 0.3723% / 0.6247% |
| Q4_K | 8 | 0.2703% | 0.5671% | 0.3734% / 0.6794% |
| Q6_K | 4 | 0.0180% | 0.0192% | 0.3755% / 0.3751% |
| Q6_K | 8 | 0.0179% | 0.0187% | 0.3751% / 0.3747% |

In all eight pairs the highest-scoring row matched for every column.
Each MMVQ top-two margin exceeded twice that column's largest absolute
cross-path difference. Width 4 reuses the first four input columns
of width 8 and BA repeats AB's data. These synthetic rows are not
model logits; the check says nothing about close token decisions.

## Decision

Width 8 is the candidate for a **warm verification-path** test.
MMQ saved 25.6–29.9% of warm kernel time for Q4_K and 13.7–14.2%
for Q6_K. Keep MMVQ at width 4. The measurements do not identify
the crossing point at widths 5–7. Q6_K is the narrower first
candidate if preserving arithmetic is the priority: its measured
width-8 change was much smaller than Q4_K's, though still nonzero.
The kernel win does not measure accepted tokens, recurrent rollback,
attention at 128K, first response, or sustained model throughput.
Do not change the default dispatch or promote the candidate from
this screen.

`2026-12-11_153400_same-width-mmvq-mmq` recorded the first
fixture's linker failure: an unused copied selector referenced
`ggml_is_quantized`. No GPU run occurred in that attempt. The
corrected `2026-12-11_153449_same-width-mmvq-mmq` omitted that
selector, compiled the MMVQ/MMQ fixtures in 16.94/20.55 s,
and retained the timings, first and warm arrays, and CPU references.
The raw `results.json` SHA-256 is
`a6b04769bd30727111c25e8a70c0d956772ecc401114718eb8f48c076c01c869`.
The controller was unloaded at 131,072 context before and after;
the guarded stop SHA-256 matched and the private backend was not
listening. No model ran.

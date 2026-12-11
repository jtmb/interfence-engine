# Narrow verification cost targets for retrieval

`mxjizwxk-k1-aw453p`. Only the code references at 8192 active positions
can afford a narrow batch priced at one synthetic serial pass. This is a
reason to screen short batches on code, not a measured speedup.

Use `scripts/benchmarks/narrow_dispatch.py` with a `.lengths` file from
`2026-12-11_164848_retrieval` (hashes in `8c91b3c`) and the combined
`results.json` from `163417` (8192 active) or `163101` (131072 active).
Use both orders independently. These are fixed synthetic costs at full
cache capacity and 485691 code or 297053 prose reference positions.

Keep the serial and width-eight options from `8c91b3c`. Add **one**
alternative width per experiment. Its flat price buys any advance from
one through the smaller of width and recorded advance. This assumes the
same causal proposal prefix, including correction or bonus and document
tails. It lets even a mismatch use a cheaper narrow pass if available.
The selector knows the future for free. Draft, switching and omitted
engine costs are zero.

Binary search the largest narrow price at which minimum total time
divided by all IDs stays at or below 1000/60 ms. Higher prices cannot
lower minimum cost. Bracket width below 0.0001 ms; entries below are
approximate to 0.001 ms, forward / reverse. An independent forward
shortest-path pass confirmed all 32 signs at displayed price ±0.001 ms.

| Domain / active | Serial ms/ID | Width 2 ceiling ms/batch | Width 4 ceiling ms/batch |
| --- | ---: | ---: | ---: |
| Code / 8192 | 24.055 / 24.149 | 38.676 / 38.109 | 48.598 / 47.896 |
| Prose / 8192 | 24.055 / 24.149 | 21.007 / 21.006 | 22.739 / 22.739 |
| Code / 131072 | 48.440 / 48.665 | 24.793 / 24.793 | 31.399 / 31.399 |
| Prose / 131072 | 48.440 / 48.665 | 20.928 / 20.928 | 22.739 / 22.739 |

If each narrow batch costs exactly one serial pass, ideal ms/ID are:

| Domain / active | Width 2 | Width 4 |
| --- | ---: | ---: |
| Code / 8192 | 14.855 / 14.920 | 12.768 / 12.818 |
| Prose / 8192 | 18.997 / 19.073 | 17.631 / 17.700 |
| Code / 131072 | 28.925 / 29.046 | 25.712 / 25.831 |
| Prose / 131072 | 38.053 / 38.227 | 35.504 / 35.669 |

Prioritize a width-two projection screen at shorter active length:
if projections alone exceed the corresponding budget under comparable
conditions, adding attention and replay cannot rescue that cost model.
Passing would still require integrated timing, an implementable selector
and actual target acceptance. No live model or guard operation.

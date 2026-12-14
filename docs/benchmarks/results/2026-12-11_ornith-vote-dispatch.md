# Proposal confidence versus hit history

`mxjjjv5f-m7-vie2s6`. Using current proposal votes before verification
beats the streak rule and fixed pairs in the matched synthetic table.
It still misses 16.667 ms per reference ID in both orders and domains,
even before adding any draft, selector or omitted engine costs.

## Frozen choice

Use the `8c91b3c` training and replay inputs. `retrieval_draft.cpp
--shares` emits seven winning-weight fractions followed by the observed
advance at every start, with a blank separator after each document.
The fractions use only the frozen index, committed prefix and previous
proposed IDs. No postings means zero confidence. All 782744 advances
matched the old traces, including the document tails.

Pass only the first seven columns to `vote_dispatch.widths`. Cap each
fraction at 0.95. The estimated probability of retaining at least k
IDs is the product of the first k−1 capped fractions, starting at 1.
For each width, difference consecutive survival probabilities, ending
with zero after the width. Weight the retained costs by those masses
and divide by the sum of survival probabilities. Choose the lowest
ratio, narrower on ties. These are heuristic probabilities: a single
long suffix can dominate the votes. No fitting or threshold sweep.

Use the mean of both orders from `536a28b` for each decision price
(`causal_dispatch.prices`). Score the same choices separately against
each order. At a visited start, consume the lesser of the chosen width
and actual advance. No advance or remaining length enters the choice.
Target sampling and acceptance are outside this offline predictor.

| Domain | Steps | IDs via 1 / 2 / 8 | Forward / reverse ms per ID | Fixed pair |
| --- | ---: | ---: | ---: | ---: |
| Code | 270624 | 26439 / 298404 / 160848 | 17.0194 / 17.0622 | 18.0852 / 18.1409 |
| Prose | 236316 | 46718 / 240995 / 9340 | 21.4254 / 21.4826 | 21.5226 / 21.5556 |

For these fixed choices, reaching the target would require 2.07–2.32%
lower verifier time on code and 22.21–22.42% on prose. The small prose
gain has no established significance. These are reused reference texts,
not actual target samples or proof of live performance. No model load;
unloaded boundary checks and unchanged watchdog digest.

Checks: independent scalar expected-cost calculations matched 1024
vote vectors. Changing the current token and future suffix at 100
boundaries left all seven fractions unchanged through the decision.
The initial test parser missed the blank document separator; after
accounting for it all 5350 advances matched `--all-starts`. Per-document
reconstruction from saved widths and prior traces reproduced every
retained histogram and all four costs using raw CUDA timing rows.

Private `2026-12-11_171323_confidence` SHA-256 receipts:

- `results.json`: `8c1bb2a0826d85e26905da25bc99b3908ca9a3b4e1061b6e1789e15b0942a91a`
- `code.widths`: `d1063335344476c339a898aae03b5e5e61867c437dbf46cc266c0b02d7e87305`
- `prose.widths`: `9bf0a370562d2b428788325300e5e64d0e6ea7e0dfe01734874dc88533c896f0`

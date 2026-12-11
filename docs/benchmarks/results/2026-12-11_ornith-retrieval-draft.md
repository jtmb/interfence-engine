# Interpolated retrieval draft and ideal dispatch

`mxjipepl-ix-mfl5hn`. The stronger CPU draft improved held-out IDs per
step by 18.10% on code and 10.37% on prose over the causal-copy screen
in `2657430`. Reject unconditional width eight. Even a selector with
advance knowledge of all matches misses 60 tokens/s in these fixed cost
scenarios. This is not measured Ornith acceptance or a bound on other
models, verification widths or real inference.

## Method

Use the same hash-checked, document-disjoint manifest and native
zero-tensor tokenizer as `2657430`. This is an exploratory comparison on
the same held-out data, not fresh confirmation. Boilerplate can overlap.
No Pelican data or benchmark answers. Fit two independent frozen
continuation indexes from the first 2M training IDs at most per domain.
No training or calibration on the test split.

Build `scripts/benchmarks/retrieval_draft.cpp` with MSVC `/std:c++17
/O2 /EHsc /W4`. Supply decimal whitespace-separated training document
count and length-prefixed ID vectors, followed by the same format for
test. The training index stores one- and two-token postings within
documents. For each prediction:

- Give one vote to each of the most recent 32 matching single-token
  continuations in training order.
- For the last 128 training and 64 current-document pair matches, add
  2 to the power of the matching suffix length (2 to 16); multiply the
  current-document contribution by eight. Only previously committed
  IDs are available to this local lookup. Reset it per document.
- Break ties by lowest ID; use the training mode if no hits. Append
  each prediction to the query, not to the lookup tables. Generate
  seven before comparing to the reference. Advance by consecutive
  matches plus a correction or bonus, capped at document end.

## Measured CPU execution

Single process per domain, steady clock for proposal plus committed
history indexing, excluding comparison, document input, setup and
teardown. Fit includes training input parsing. First, upper median,
nearest-rank p95 and mean are microseconds per step.

| Domain | Train IDs / fit s | Held-out docs / IDs | Steps | First / median / p95 / mean | First match / all seven | IDs/step |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Code | 1862034 / 0.669 | 86 / 485691 | 230298 | 44.6 / 10.5 / 23.1 / 11.698 | 37.54% / 6.54% | 2.1090 |
| Prose | 2000000 / 1.459 | 62 / 297053 | 214324 | 36.9 / 9.4 / 18.2 / 10.222 | 23.68% / 0.28% | 1.3860 |

Retained counts for lengths one to eight, including short tails:

```text
code  143866 36115 15033 7779 5081 4042 3333 15049
prose 163580 32889 10484 3969 1647  760  388   607
```

Charge each retained length the matching warm median from `f2700eb`
or `32bf091`, plus mean CPU draft time. Forward / reverse ms per step:

| Domain | Affordable at 60 | 8192 active | 131072 active |
| --- | ---: | ---: | ---: |
| Code | 35.149 | 65.131 / 65.592 | 113.654 / 114.210 |
| Prose | 23.100 | 65.147 / 65.618 | 113.685 / 114.267 |

## Can choosing when to draft rescue this predictor?

The second build added `--all-starts`. Emit one digit per reference
position recording the available advance with that exact prior history.
The input hashes matched the timed run and following those advances
reconstructed both retained histograms. Of 485691 code starts, 147112
support at least four and 64557 support eight. For 297053 prose starts
the corresponding counts are 15140 and 2221.

`scripts/benchmarks/draft_dispatch_bound.py` minimizes total cost
backwards from each document end. At each position allow either one
serial token at the eight-pass serial median divided by eight, or any
advance through the available length at the corresponding width-eight
batch median. Even allow discarding correct proposals. Give the selector
the entire match trajectory for free, with zero drafting or switching
cost. The selector never feeds back into proposal generation.

| Ideal ms per reference ID | 8192 forward / reverse | 131072 forward / reverse |
| --- | ---: | ---: |
| Code | 17.441 / 17.528 | 33.311 / 33.455 |
| Prose | 22.486 / 22.589 | 44.227 / 44.434 |

All exceed 16.667 ms. The serial amortization and fixed synthetic
medians are assumptions; no real model state, sampler, prefill, recall
or live memory equivalence follows. Narrower batches require their own
measurements. No model load; controller unloaded and marker unchanged.

Checks: direct brute-force voting matched both histograms on 21 small
documents (1035 IDs). Exhaustive enumeration matched 200 tiny dispatch
cases. An independent forward shortest-path calculation reproduced all
eight full-data ideal costs to within 0.001 ms total per cell.

Private `2026-12-11_164848_retrieval` SHA-256 receipts:

- `results.json` (before adding all-start mode): `f932d058b27fff7a46e7d3be08390952f213c2b1119472ced1bfed91b3e74e90`
- `oracle.json`: `844ed30d550673233e3eff43acf5bae765a1c8b3a4fff0334df5cdb72d35f1ff`
- `code.lengths`: `c43beb7ca342daa02f59d18af4811c2619fce08832ca823322f19f0118a17990`
- `prose.lengths`: `91b147dc9ecf722c6458486c9ddbde23975e65b63513bd32636ee2e257da5c0e`

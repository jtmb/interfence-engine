# CPU draft cost and held-out prefix replay

`mxjiboew-hp-p75crd`. Reject both drafts for unconditional width-eight
verification. Even the better code replay can afford only 29.76 ms per
step at 60 tokens/s. The shorter synthetic verifier alone costs over
65 ms on that prefix distribution. **These are reference matches, not
Ornith acceptance measurements.**

## Inputs and accounting

Use the `152123_code-vocab-upper-bound` joint manifest (SHA-256
`1848da801f4644d3f688d52a8201f5b8ecc3291a0332b5072f8e52eff8550a5e`).
Check every document hash, split and token count. Python standard
library files use SHA-256(relative path) modulo five equal to zero
for holdout. WikiText-2 raw uses the published train/test split.
Exclude exact train/test duplicates and the Pelican prompt. Sibling
files and boilerplate can still overlap. No benchmark prompts, answers
or held-out tokens were used to train or update the predictors.
The native vocabulary-only fixture used a header with zero tensors,
no GPU layers and no added or parsed special tokens.

`scripts/benchmarks/draft_prefix_replay.py` fits separate models to the
first 250,000 training tokens per domain in manifest order. Predict the
most frequent token after the longest known suffix of up to four IDs,
breaking ties by lowest ID. Freeze the tables (288,764 code contexts,
520,793 prose). The second exploratory pass first searches the previous
4096 committed IDs within that document for the latest continuation
of the longest matching suffix of length 16 down to four. Require all
seven continuation IDs already in history; otherwise use the frozen
predictor. No cross-document history. Same test set, not a fresh
confirmation of the second method.

Generate seven proposals before reading the reference continuation.
Advance by consecutive matches plus one reference correction or bonus,
capped at document end. First and all-seven percentages divide by
all steps. Timings are Python wall microseconds per seven proposals,
including history slicing, packing and search as applicable, excluding
training, tokenization, comparisons and verifier execution. First-call
times are not independent cold starts.

| Draft / domain | Steps | First match | All seven | IDs/step | First / mean / median / p95 us |
| --- | ---: | ---: | ---: | ---: | ---: |
| Frozen code | 311682 | 23.566% | 1.824% | 1.5583 | 32.9 / 2.389 / 2.3 / 3.1 |
| Frozen prose | 243688 | 15.836% | 0.016% | 1.2190 | 64.7 / 2.721 / 2.6 / 3.7 |
| Copy + frozen code | 271993 | 28.863% | 3.356% | 1.7857 | 55.8 / 121.359 / 142.3 / 175.4 |
| Copy + frozen prose | 236542 | 17.136% | 0.156% | 1.2558 | 48.0 / 110.393 / 125.1 / 169.1 |

86 code documents (485691 tokens), 62 prose articles (297053 tokens).
Copy supplied 43095 and 12748 proposals of seven IDs respectively.
The realized step counts by retained length 1 through 8 were:

```text
frozen code   238255 36744 13382 6969 5095 3886 1673 5678
frozen prose  205121 28549  6783 2203  666  259   67   40
copy code     193508 33991 13505 8659 5818 4746 2644 9122
copy prose    196031 28795  7251 2556  935  408  196  370
```

## Cost sensitivity

Add measured total proposal time to the dot product of each histogram
and the corresponding eight warm medians from `f2700eb` or `32bf091`.
Divide by steps. Budget is reference IDs per step times 1000/60.
All figures in ms/step, forward / reverse. These are fixed active-KV
cost scenarios, not growing-context model trajectories.

| Draft / domain | Budget | 8192 | 131072 |
| --- | ---: | ---: | ---: |
| Frozen code | 25.972 | 65.137 / 65.605 | 113.674 / 114.240 |
| Frozen prose | 20.316 | 65.142 / 65.612 | 113.685 / 114.261 |
| Copy + frozen code | 29.761 | 65.252 / 65.717 | 113.784 / 114.345 |
| Copy + frozen prose | 20.930 | 65.249 / 65.719 | 113.791 / 114.367 |

Independent accounting reproduced all 16 cost cells. A direct search
oracle matched 4800 suffix cases. A known-sequence check covered a
correction, full bonus, document reset and a partial tail.

The native target-only comparison in `common/sampling.cpp` stops at
the first unequal sampled ID or early EOG. Production evaluation needs
actual target IDs, sampling settings and stop boundaries; re-encoding
text does not guarantee the same tokenization. The vendored native
server has `return_tokens`, but the managed path has not been qualified
for that capture. The 17 examined managed reports contained no such
trace. No live inference, actual rejection sampling, near-filled recall,
or quality claim. The controller stayed unloaded at 131072 and the
watchdog marker hash matched before and after both runs.

Private `2026-12-11_163848_draft-replay` SHA-256 receipts:

- `results.json` (frozen, before adding optional copy): `b2498b1045607e6deeff60681ba937c25c30169809174ff8e8478ed8b5d69b7f`
- `copy.json`: `9b500e7b374066daaecb5c2e5bded9268da86ee3b1f5b9bdec58517c204c1051`

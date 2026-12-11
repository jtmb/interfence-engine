# Six-token CPU auxiliary draft

`mxjkbiue-oq-rd2sew`. Reject this classifier for fixed pairs. It
improves slightly on the 2048-label bigram baseline in `3fd14db`,
but loses to full-count backoff. Even perfect switching between
the classifier and backoff cannot achieve the prose budget here.

## Frozen screen

Use the same hash-checked, document-disjoint prose split and zero-tensor
tokenizer as `b5ba3ec`. This is reused exploratory text, not sampled
Ornith IDs. No Pelican material, test fitting or calibration. Fit
`context_draft.fit` on the first 2M training IDs only. Map the top
2048 training IDs (lower ID wins frequency ties) to individual labels,
all others to OTHER. Each document begins with six padding positions.
The six previous IDs index 32-dimensional embeddings, concatenated
before a 128-unit ReLU layer and 2049-way softmax. Train OTHER but
exclude its aggregate logit when proposing an individual ID.

NumPy 2.5.3 FP32, two OpenBLAS threads, seed 63, one shuffled epoch,
batch 512, Adam learning rate 0.003. Fit 52.730 s. Evaluate with
`examples(test, labels)` in 600 batches, passing only columns 0–5
to `predict`; column 6 is the reference label. Batch prediction took
2.526 s. Every 50th visited pair start also ran singly: 4991/4991
top IDs agreed, mean 34.24 microseconds including Python slicing
and result collection but excluding context preparation.

## Matched reference replay

62 articles, 297053 IDs, 296991 nonfinal starts. Use `af91823`
interleaved B prices, 8192 active positions, 131072 capacity. Walk
each document separately, advancing two for a nonfinal hit and one
otherwise. Costs exclude drafting and omitted engine operations.

| Draft | Nonfinal hits | Full / steps | Full share | Forward / reverse ms per ID |
| --- | ---: | ---: | ---: | ---: |
| Classifier | 60890 | 47513 / 249540 | 19.04% | 20.7423 / 21.2681 |
| Backoff | 86687 | 62860 / 234193 | 26.84% | 19.4374 / 19.8889 |
| Ideal union | 103933 | 73978 / 223075 | 33.16% | 18.4921 / 18.8897 |

Union assumes free knowledge of which predictor hits at each position.
The classifier uniquely covers 17246 nonfinal starts. Even this union
falls short of the 47.34% / 49.77% full-step requirement. A separate
nonoverlapping scan and raw timing medians reproduced the table.
All 215 parameters of a small FP64 fixture passed central gradient
differences within 1e-6. Eight suffix edits, padding, OTHER and reset
checks passed. Controller unloaded at both boundaries; unchanged
watchdog digest. No live inference, speed qualification or deployment.

Private `2026-12-11_173402_mlp` SHA-256:

- `results.json`: `723abf5d3c388937b14cdd867f2160ee1f797db80fc3ba48fcebeabe007b6cbf`
- `draft.npz`: `bfc0c427c2e6f146d637f14d822e68ce27f4d1fc035e4432bb2e6a1191dde9ed`
- `prose.lengths`: `f7d5169c1ee7f8775b75f63a813ffb1016cb6e0976d5a5c59b2bbe6200fdad96`

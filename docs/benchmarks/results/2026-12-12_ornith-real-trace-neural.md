# Neural draft on real Ornith IDs

`mxk1hewu-12g-m2112h`. A small trained next-token draft reached 13.50%
held-out accuracy, below the 20.55% order-4 backoff baseline on the same
positions. With this little real data, learning does not beat counting.

## Setup

Six live traces from `2026-12-12_live-trace/batch-1`, 512 real IDs each.
Traces 1 and 4 held out; 0, 2, 3 and 5 train (2,032 usable positions,
718-token training vocabulary). Model: four-token context, 32-wide
embedding, 128-wide tanh hidden layer, softmax over the training
vocabulary; Adam, 1,500 full-batch steps. Final training loss 0.0737,
well below anything the held-out set supports, so the model is heavily
overfit. Unseen context or token falls back to the most frequent
unigram. `real_trace_neural.py` is generic and takes the private batch
directory.

| Predictor | Held-out top-1 |
|---|---:|
|Order-4 backoff counts|0.2055|
|Neural MLP|0.1350|

1,022 held-out positions. An earlier run crashed on short contexts
below the four-token window; the guard is fixed and this run is the
recorded one.

## Limits

Three thousand IDs cannot train a real draft, and this experiment does
not show that a neural draft cannot win with more data - only that it
loses at this scale. Neither figure is an acceptance measurement, and
both stay far below the roughly 60% width-eight verification
break-even. Traces remain private; no prompt or output text is
reproduced here.

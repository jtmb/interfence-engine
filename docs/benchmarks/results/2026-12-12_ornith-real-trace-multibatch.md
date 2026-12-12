# Multi-batch real-ID draft

`mxk3am4u-135-v7k8qa`. Tripling the real trace data raised both drafts but
did not let the neural model beat counts. Held-out top-1 is 24.46% for
order-4 backoff and 16.93% for the MLP, against a roughly 60% width-eight
verification break-even.

## Setup

Two live batches: `batch-1` (six prompts) and `batch-2` (twelve fresh
prompts), 9,216 real sampled IDs total under one settings record. Batch-1
traces 1 and 4 stay held out exactly as in the earlier single-batch runs,
so the comparison is matched; everything else trains (8,128 usable
positions, 1,921-token vocabulary). Same MLP shape as before: four-token
context, 32-wide embedding, 256-wide tanh hidden layer, softmax over the
training vocabulary, Adam, 3,000 steps. `real_trace_multibatch.py` takes
one or more private batch directories.

| Predictor | One batch | Two batches |
|---|---:|---:|
|Order-4 backoff|0.2055|0.2446|
|Neural MLP|0.1350|0.1693|

Training loss settled at 0.1342. Both predictors improved by 3-4 points
with more data, and the neural one still trails counts by 7.5 points.

## Limits

Three prompts' worth of held-out IDs and about nine thousand training IDs
cannot establish a real draft. The ~60% break-even is a bar these
predictors do not approach, and the pricing behind it is optimistic.
Neither figure is an acceptance measurement. Traces remain private; no
prompt or output text is reproduced.

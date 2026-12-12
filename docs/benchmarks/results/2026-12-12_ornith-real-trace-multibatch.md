# Multi-batch real-ID draft

`mxk3am4u-135-v7k8qa`. Tripling the real trace data raised both drafts
but did not let the neural model beat counts. Held-out top-1 is 24.46%
for order-4 backoff and 16.93% for the MLP, against a roughly 60%
width-eight verification break-even.

## Setup

Two live batches: `batch-1` (six prompts) and `batch-2` (twelve fresh
prompts), 9,216 real sampled IDs total, one settings record across both.
Batch-1 traces 1 and 4 stay held out exactly as before, so the split is
matched with the earlier single-batch runs; everything else trains
(8,128 usable positions, 1,921-token vocabulary).

The MLP is four-token context, 32-wide embedding, 256-wide tanh hidden
layer, softmax over the training vocabulary, Adam, 3,000 steps. The
earlier one-batch neural figure of 0.1350 used a smaller network
(128-wide, 1,500 steps) and is not comparable; the matched one-batch
rerun with this configuration gives 0.1311. `real_trace_multibatch.py`
takes one or more private batch directories, asserts equal settings
across batches, asserts unique batch/index pairs, and refuses an extra
batch that repeats a held-out prompt.

| Predictor | One batch | Two batches |
|---|---:|---:|
|Order-4 backoff|0.2055|0.2446|
|Neural MLP, same configuration|0.1311|0.1693|

Backoff gained 3.9 points and the neural draft 3.8 from the added data.
The neural draft still trails counts by 7.5 points.

## Limits

Two held-out prompts (1,022 positions) and about nine thousand training
IDs cannot establish a real draft. The ~60% break-even is a bar these
predictors do not approach, and the pricing behind it is optimistic.
Neither figure is an acceptance measurement. Traces remain private; no
prompt or output text is reproduced.

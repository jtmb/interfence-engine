# Backoff order sensitivity on real Ornith IDs

`mxk0qtn5-11z-szg88m`. Increasing the draft context from one token to
four tokens raised held-out top-1 accuracy only from 19.08% to 20.55%
on the captured real traces. Even with longer context this count-based
draft stays far below the roughly 60% width-eight verification
break-even.

## Setup

Six live traces from `2026-12-12_live-trace/batch-1`, 512 real sampled
IDs each under one generation-settings record. Traces 1 and 4 held out;
traces 0, 2, 3 and 5 train. `real_trace_orders.py` predicts each
held-out next token from the longest context seen in training, backing
off to shorter contexts, then to the most frequent unigram. Ties pick
the lower token ID. 1,022 held-out positions per order.

| Max order | Hits | Accuracy |
|---:|---:|---:|
|1|195|0.1908|
|2|208|0.2035|
|3|208|0.2035|
|4|210|0.2055|

Higher orders add almost nothing because four training traces rarely
repeat a longer context, so the predictor falls back. A neural draft
could generalize where counts cannot, but this measurement does not
show it, and the trace is 3,072 IDs from six prompts. No training was
performed and these figures are not an acceptance measurement. Traces
remain private; no prompt or output text is reproduced here.

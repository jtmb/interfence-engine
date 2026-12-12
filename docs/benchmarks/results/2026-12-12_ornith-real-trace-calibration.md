# Draft calibration on real Ornith token IDs

`mxjyft16-10x-ijioyv`. A tiny backoff draft reaches 8.51% held-out
next-token accuracy on the captured real traces. Width-eight
verification needs roughly 60-70% acceptance to beat serial decode, so
this confirms the draft gap on real data rather than closing it.

## Data and split

Six live traces from `2026-12-12_live-trace/batch-1`, 512 real sampled
IDs each with one identical `generation_settings` record (temperature
0.8, top-k 40, top-p 0.95, min-p 0.05). Traces 1 (code) and 4 (prose)
are held out; the other four train the draft. Held-out positions: 1,022.

Draft: order-1 counts with unigram backoff, top-1 next token.
`real_trace_calibration.py` is generic and takes the private batch
directory.

| Held-out trace | Kind | Accuracy |
|---|---|---:|
|1|code|0.0939|
|4|prose|0.0763|
|Pooled| |0.0851 (87 of 1,022)|

## Re-pricing width-eight verification

Assume independent per-position acceptance `p` and a greedy verifier.
New tokens per 8-token verify are `1 + sum(p^i, i=1..8)`. Costs use the
reviewed synthetic measurements: serial eight width-one tokens
414.7581 ms and combined width-eight batch 130.9146 ms.

| p | New tokens | ms per new token | Ratio to serial 51.84 ms |
|---:|---:|---:|---:|
|0.0851|1.093|119.77|2.31|
|0.30|1.429|91.64|1.77|
|0.50|1.996|65.59|1.27|
|0.60|2.475|52.90|1.02|
|0.70|3.199|40.93|0.79|

Break-even is near `p = 0.6`; a useful margin needs `p = 0.7` or more.
The measured 0.085 is 7 times short.

## Limits

Three thousand IDs from six prompts cannot train or judge a real draft,
and the independent-acceptance assumption is optimistic because errors
cluster. Neither the accuracy nor the pricing is an acceptance
measurement. The traces remain private; this report contains no prompt
or output text.

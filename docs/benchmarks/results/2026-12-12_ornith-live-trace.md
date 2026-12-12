# Real sampled target token traces from the live Ornith server

`mxjelpln-94-zsukj0`. The managed chat API returns the actual sampled
token IDs when a request sets `return_tokens: true` and `verbose: true`.
The `__verbose` object held `tokens`, `generation_settings`,
`tokens_predicted`, `tokens_evaluated`, `stop` and the slot record.
This is the trace the draft track needed and could not collect while
inference was fenced.

## Captured batch

Six requests, three code-style and three prose-style prompts, each
capped at 512 output tokens. All finished by the cap with `stop: true`.

- 3,072 sampled IDs, saved privately as `trace-*.json` under
  `artifacts/nvidia-1660ti/2026-12-12_live-trace/batch-1/`.
- One distinct `generation_settings` across all six: temperature 0.8,
  top-k 40, top-p 0.95, min-p 0.05, seed 4294967295, plus the server's
  remaining fields.
- Warm decode about 22.0-22.5 tok/s after a first request that included
  the model load (3.528 tok/s across 512 tokens).
- Each record also keeps the full reasoning and content text, finish
  reason and usage counts, so IDs and text can be cross-checked.

The first attempt at this batch was stopped by the allocation guard's
physical RAM early-stop limit before any request completed. That stop
retired through the supported resource path and no admission marker
remains. No guard setting was changed, and no user process was touched.

## Use and limits

These are real target IDs under production sampling, so they can seed
calibration and held-out draft evaluation with genuine Ornith
statistics rather than re-tokenized text. They are three thousand IDs
from six prompts: far too few to train or judge a draft, and not an
acceptance measurement. Evaluation prompts, the Pelican prompt and any
held-out tests stay separate from training data.

Reproduce with `artifacts/nvidia-1660ti/2026-12-12_live-trace/capture.py`
against the controller; the exact prompts and outputs stay private.

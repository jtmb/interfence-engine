---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"ornith-abliterated-mtp-variants","title":"Abliterated Ornith builds can drop the MTP block - check the tensor count","tags":["ornith","gguf","mtp","abliterated","performance"],"kind":"observation","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-ornith-uncensored.md","docs/benchmarks/results/2026-11-09_ornith9b-q8-speed-screen.md"]}
---

Not every uncensored Ornith 1.5 9B GGUF keeps the model's integrated MTP layer,
and the difference is visible before downloading the weights.

- `junafinity/Ornith-1.5-9B-uncensored-GGUF-8bit` Q8_0: **427 tensors**, no
  `blk.32` NextN block. Loaded and answered correctly at **65.3 tok/s** with zero
  draft activity.
- `OBLITERATUS/Ornith-1.5-9B-OBLITERATED` Q8_0: **442 tensors**, full
  `blk.32.nextn.*` set, `qwen35.nextn_predict_layers=1`, `block_count=33`.
  Measured **122.31 tok/s** on the same kind of short code reply with MTP-3
  (73/117 drafts accepted).

The stock model has 442 tensors, so 442 is the marker of an intact MTP head.
Check the header before committing to a multi-gigabyte download:
`scripts/runtime/inspect_remote_gguf.py` reports `tensor_count` and the tensor
names, and the file size alone is a strong hint (9.786 GB with MTP versus 9.528 GB
without, for Q8_0).

The runtime now pins the intact build as `ornith_uncensored`, reads its header
from `headers/<selection>.json`, and refuses a missing NextN set rather than
silently running without speculation.

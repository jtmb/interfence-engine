---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"qwen4-resident-ple-engine-no-mtp","title":"Qwen4 needs a resident PLE table, a qwen4exp engine, and no MTP sidecar","tags":["qwen4","llama.cpp","gguf","mtp","performance","memory"],"kind":"tested-lesson","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-qwen4-install.md"]}
---

Qwen4-35B-A3B (`general.architecture=qwen4exp`) carries a 10.7 GiB
per-layer-embedding (PLE) n-gram table that is read for every token, and its
MTP head ships as a separate sidecar GGUF (`blk.40.nextn.*`), not inside the
main file. Both facts change the recipe.

Measured on this machine (RX 7900 XT, 32 GB RAM, Q4_K_M), one short code
request per configuration:

- **The PLE table must stay resident.** The model card's default (`--lazy-mode
  auto`, mmap) re-reads it from disk per token: 8.8 tok/s prefill, 17.2 decode.
  `--load-mode none --lazy-mode off` keeps it in RAM: 260 tok/s prefill, 48.8
  decode.
- **Do not use the MTP sidecar.** The same placement with `--spec-type
  draft-mtp` and `--spec-draft-model mtp-Qwen4-35B-A3B-Q8_0.gguf` measured 22.6
  tok/s; without it, 48.8. Three draft passes through a separate 1.9 GiB model
  cost more than the ~2.2 tokens per step they add. CyberTiel's MTP is an
  integrated NextN block, so its speed does not transfer.
- **Place experts the CyberTiel way.** `--override-tensor` keeping only the
  gate/up expert tensors of a block prefix on the CPU (plus
  `per_layer_token_embd.weight=CPU`) keeps the down projections on the GPU.
  That pattern alone did not change decode: the token graph already ran at two
  splits with `--n-cpu-moe`, so placement was not the cause of the slow figure
  (the prompt graph went from 22 splits to 32).
- **The engine must be new enough.** The GGUF needs a llama.cpp with `qwen4exp`
  support (b12969 or later); b13024 was verified by version string and by the
  `llama_model_qwen4exp` symbols.
- **RAM is the binding limit.** Resident weights are ~30.7 GiB, so a 20 GB GPU
  plus 32 GB RAM leaves the model needing ~15.5 GiB of system RAM (measured CPU buffers: 11.5 GiB model + 4.2 GiB repacked experts). With Discord,
  Spotify and OpenCode running, one request drove available RAM to 172 MB and
  the interactive guard stopped the model; trimming idle working sets restored
  enough. `--no-repack` would save 4.3 GiB of RAM but dropped prefill from 260
  to 84 tok/s, so it is not used.

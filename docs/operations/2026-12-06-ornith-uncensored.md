# Ornith uncensored added; two models retired - 2026-12-06

## Retired models

Owner instruction: delete the two models shown in the app.

- `qwen3.6-35b-a3b-hauhaucs-q4km-llamacpp` - weights
  `F:\Strata-data\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive`
  (2 files, 22,066,041,088 bytes). Profile kept as a recipe.
- `qwen3.8-9b-distill-q8_0` - weights
  `F:\Strata-data\models\empero-ai\Qwen3.8-9B-Distill-GGUF` (1 file,
  9,786,060,096 bytes). Profile kept as a recipe.

Both catalog entries removed; receipt
`D:\Codex\strata\evidence\2026-12-06-model-retirement-qwen36-qwen38.json`
(29.66 GiB, file hashes recorded). Empty vendor folders removed.

## Uncensored Ornith: two builds, one has MTP

The first uncensored build tried was `junafinity/Ornith-1.5-9B-uncensored-GGUF-8bit`
Q8_0. Header inspection showed **427 tensors** against the stock model's 442: the
15-tensor `blk.32` NextN/MTP block was missing. It loaded and answered correctly
but ran at **65.3 tok/s** with no draft activity, because there is nothing to
speculate with.

`OBLITERATUS/Ornith-1.5-9B-OBLITERATED` Q8_0 has **442 tensors** and the same
`blk.32.nextn.*` set, plus `qwen35.nextn_predict_layers=1` and
`block_count=33`. That is the build now installed.

## What was installed

- Model: `Ornith-1.5-9B-OBLITERATED-Q8_0.gguf`, 9,786,060,064 bytes, sha256
  `e632573df9285acbceac28293ca19d95ffdbd108c05f39d54604d7f97ea4330c`,
  at `F:\Strata-data\models\OBLITERATUS\Ornith-1.5-9B-OBLITERATED`.
- Catalog id `ornith-1.5-9b-uncensored-q8_0-llamacpp-pageable-b12177-msvc-greedy-draft`,
  profile `ornith_uncensored-mtp3-gpu-sampling-pageable-b12177-msvc-greedy-draft-q8-interactive.json`
  (sha256 `12e2a872d8a4fe15a576567d70cb7ec17f71746e29eba1dd1f3e75e2ad336659`).
- Same parameters as the stock Ornith: 131072 context, Q8 target/draft KV, all
  layers on Vulkan0, MTP depth 3 on the GPU with greedy drafting, backend
  sampling, pageable load mode, threads 12, batch 1024 / ubatch 256, b12177 MSVC
  engine.
- OpenCode: `strata/ornith-uncensored` added; `opencode run` answered.

Measured after load (5.73 s): 113-token code reply at **122.31 tok/s** decode,
draft 73/117 accepted (62 %), prefill 169.3 tok/s on a short prompt. The earlier
no-MTP build measured 65.3 tok/s on the same kind of request. One probe each, no
oracle; not a benchmark acceptance.

## Runtime changes (repo and deployed)

- `agentic9b_models.py`: new pinned `ornith_uncensored` entry.
- `agentic9b_runtime.py`: the selection is accepted for interactive/pageable/
  MSVC variants; greedy drafting allowed; the NextN header check now reads
  `headers/<selection>.json` instead of the stock file.
- Deployed copies patched in
  `D:\Codex\strata\runtime\cybertiel-native-allocation-d-2026-12-05` and
  `controller-source.json` re-pinned.
- Acquisition receipt `...\headers\ornith_uncensored.json` and
  `ornith_uncensored-acquisition.json`.
- One interrupted load (controller stopped mid-load) left an admission marker;
  it was cleared only after proving PID 39752 absent and port 19082 free, with
  receipt `D:\Codex\strata\evidence\2026-12-06-interrupted-ornith-load-reset.json`.

- The superseded junafinity download
  (`Ornith-1.5-9B-uncensored-Q8_0.gguf`, 9,527,501,056 bytes) was deleted after the
  OBLITERATUS build loaded and answered; the empty vendor folder was removed too.

## Limits

- One short probe per build; no independent oracle, no matched pair, no long
  context. 122 tok/s is an observation, not an accepted rate.
- The uncensored weights are a third-party abliteration; behaviour beyond the
  two test replies is untested.
- The stock Ornith profile still builds byte-identically (checked before and
  after the change).

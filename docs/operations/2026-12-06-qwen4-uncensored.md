# Uncensored Qwen4-35B-A3B: what exists and what runs (2026-12-06)

Status: **removed at the owner's request on 2026-12-06.** It was found,
downloaded, hash-verified and loaded on llama.cpp; it does **not** run on the
official Strata engine. The 23.66 GiB file, its engine config and its test output
were deleted (F: 469.34 -> 493.00 GiB free). The findings below are kept because
they explain why third-party GGUFs cannot use the fast engine.

## The question

The owner asked whether uncensored ("abliterated") Qwen4 tables exist yet.

**They do, in quantity.** A Hugging Face search for Qwen4 plus
abliterated/uncensored/obliterated/heretic/decensor returned **271 distinct
repositories**. The leaders by downloads:

| Repository | Downloads | Q4 file | MTP |
| --- | ---: | ---: | --- |
| `AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF` | 1,876,298 | 35.93 GiB Q4_K_M | not stated |
| `Abiray/Qwen4-35B-A3B-Uncensored-abliterated-i1-GGUF` | 139,762 | 33.54 GiB Q4_K_M | not stated |
| `Chungulus/Qwen4-35B-A3B-Uncensored-Q4_K_M-GGUF` | 13,888 | 33.08 GiB Q4_K_M | separate sidecar repo |
| `IceKnight/Qwen4-35B-A3B-OBLITERATED-GGUF` | 3,472 | 23.66 GiB Q4_K_XL | **`blk.40` present** |

## What was taken, and why

`IceKnight/Qwen4-35B-A3B-OBLITERATED-GGUF`, file
`Qwen4-35B-A3B-OBLITERATED-no-ple-Q4_K_XL.gguf`. It was chosen over the much
larger AtomicChat build because it is the only candidate whose card states it
keeps the `blk.40` MTP layer and is exported `--no-ple` specifically to pair
with a stock Qwen4 PLE table — the split layout this machine already has. It
also comes from OBLITERATUS, the same publisher as the uncensored Ornith in use.

Verified, not assumed:

- size 25,404,833,888 bytes (23.66 GiB); sha256
  `737d1539b6da11402a3b4ad727e56167bdbbde8bdc374e0b841f07e2613875fd`, matching
  the published LFS digest. `acquisition.json` sits beside the weights at
  `F:\Strata-data\models\uncensored\qwen4-35b-a3b-obliterated\`.
- header parsed (`artifacts/temp/parse_gguf.py`): architecture `qwen4exp`,
  911 tensors, **30 `blk.40.nextn.*` tensors**, so the MTP head survived the
  abliteration. The PLE n-gram table is absent as stated, and the stock PLE GGUF
  supplies it.

## Engine compatibility

- **Official Strata engine (`q4_lite`, port 8083): refuses it.** Starting
  `serve\server.py` with a config pointing at the GGUF dies with
  `open: Invalid .strata magic (expected STRATA\0\1)`. That engine loads only
  signed `.strata` packs, so an uncensored GGUF cannot reach the 145 tok/s path.
- **llama.cpp b13024 Vulkan: loads it**, using `--ple <stock PLE GGUF>` (the
  build exposes `--ple, --shard FNAME,...`). Load time 47 s.

## Measured (llama.cpp b13024, same recipe as the censored Qwen4)

One short code request, `--spec-type none`, server-reported timings:

| metric | value |
| --- | ---: |
| decode | 25.47 tok/s |
| prefill | 56.58 tok/s |
| tokens | 106 |
| CPU model buffer | 10,986.54 MiB |
| Vulkan0 model buffer | 18,623.75 MiB |
| Vulkan_Host buffer | 5,027.31 MiB |

That is well below the 48.8 tok/s the censored ggml-org build reached. The
cause is visible in the buffers: **5,027 MiB spilled to host memory**, so the
weights did not fit the card with this expert placement. The uncensored build is
34.4 GB of files (23.66 model + 10.73 PLE) against the censored build's 30.7 GB,
so the 15-block `--override-tensor` split that suited the smaller model leaves
too much on the GPU here.

## What this means

- Uncensored Qwen4 is real, on disk, and works — at llama.cpp speed, untuned.
- The fast path is closed: it needs either an uncensored `.strata` pack, which
  only Strata can produce, or a `qwen4exp` engine component that accepts
  third-party GGUFs. Neither exists.
- Raising the 25.5 tok/s means moving more expert blocks to the CPU so the
  5 GiB spill disappears; that is a tuning task, not done here.

## Evidence

- `artifacts/temp/find_qwen4_uncensored.py` — the repository search.
- `artifacts/temp/inspect_qwen4_uncensored.py` — file lists and sizes.
- `artifacts/temp/compare_gguf_headers.py` — tensor counts across candidates.
- `artifacts/temp/parse_gguf.py` — architecture and `blk.40` verification.
- `artifacts/temp/fetch_qwen4_uncensored.py` — resumable download with hash check.
- `artifacts/temp/run_uncensored.py` — llama.cpp load and measurement.
- `D:\Codex\strata\candidate-0.1.75.2\control\strata-qwen4-35b-a3b-obliterated.json`
  — the config the official engine refused, kept as the record of the attempt.

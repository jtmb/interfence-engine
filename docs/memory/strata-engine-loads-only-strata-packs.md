---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"strata-engine-loads-only-strata-packs","title":"The official Strata q4_lite engine loads only .strata packs, so third-party GGUFs run on llama.cpp","tags":["strata-engine","qwen4","gguf","llama.cpp","format"],"kind":"tested-lesson","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-qwen4-uncensored.md","docs/operations/2026-12-06-qwen4-official-engine.md"]}
---

The official `q4_lite` engine (component `strata-q4-lite`, served on 8083 by
`serve\server.py --engine strata`) will not open a plain GGUF. Given
`--model <file>.gguf` it exits before it is ready with
`open: Invalid .strata magic (expected STRATA\0\1)`.

Consequences, tested 2026-12-06:

- A third-party or abliterated Qwen4 GGUF cannot reach the engine's fast path.
  The uncensored `IceKnight` build loaded on llama.cpp b13024 at 25.47 tok/s
  decode, while the engine's own Compact pack runs at 145.6 tok/s.
- The engine's model argument is a signed `.strata` pack. Its PLE table comes
  from a separate `--ple-gguf`; the pack and the PLE file are a matched pair.
- Strata's GGUF builds (for example `UD-Q4_K_XL`) are described as running on the
  `qwen4exp` engine, which is a different engine component from `q4_lite`. That
  component is not installed here, so "the engine accepts GGUFs" is not true of
  the engine this machine runs.
- llama.cpp is the path for any GGUF: b13024 exposes `--ple, --shard FNAME,...`,
  so a `--no-ple` build can be paired with the stock PLE GGUF.

So an uncensored Qwen4 at official-engine speed needs either an uncensored
`.strata` pack, which only Strata can produce, or a `qwen4exp` engine component
that accepts third-party GGUFs. Neither exists today.

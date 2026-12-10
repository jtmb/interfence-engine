---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"qwen4-official-strata-engine-3x","title":"The official Strata engine measured about 3x llama.cpp on Qwen4 on this card","tags":["qwen4","strata-engine","hip","rdna3","performance"],"kind":"observation","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-qwen4-official-engine.md"]}
---

Observation, not an adoption decision: on this machine the official Strata
`q4_lite` engine measured about three times llama.cpp's decode rate on the same
Qwen4-35B-A3B weights. Measured 2026-12-06 on the RX 7900 XT with 32 GB RAM,
using the server's own timings:

- short code reply: **145.6 tok/s** decode and 433 tok/s prefill, against 48.8
  and 260 on llama.cpp.
- 21,210-token prompt: **143.8 tok/s** decode and 1,845 tok/s prefill, against
  38.4 tok/s decode and 580 tok/s prefill for llama.cpp on a real 22,639-token
  prompt.
- one tool call in 0.53 s, and 22,693 tokens answered end to end in OpenCode in
  14.3 s.

The comparison is **not a matched pair**. The official engine runs its integrated
MTP drafting (55 of 72 drafts accepted on the long run); the llama.cpp figures
were taken with drafting deliberately off. The long case also used a different
prompt. Treat it as best-configuration against best-configuration, not an
engine-only measurement.

Three preconditions made it possible:

- **An engine has to be installed.** `strata components engine` reported the
  component folder empty, which is why every earlier model ran through
  llama.cpp. `strata components install-file` installs a signed package and
  test-starts it before adopting it.
- **The official Qwen4 is split.** Strata ships a `.strata` model pack plus a
  separate PLE GGUF (Compact: 10.7 GiB + 10.73 GiB), not the welded 30.7 GiB
  ggml-org file. `strata launch` refuses a generic GGUF set, and setup itself
  picks Compact over Balanced for a 20 GB card.
- **The serving stack differs.** `serve\server.py --engine strata --config
  strata-qwen4-35b-a3b-compact.json` starts `strata.exe`, which is not a
  llama.cpp backend and so is not owned by the 8082 controller. It runs on 8083
  as `strata-official/qwen4-official`; the two are mutually exclusive in RAM.

Running a second serve stack contradicts the repository's single-controller
rule, so this stays an opt-in experiment until the owner authorises an
exception. `strata launch` is also not the durable start here: setup writes the
model files to its `--models-dir`, while `launch` only has `--data-dir` and
re-downloads into it; use the generated `run-qwen4-35b-a3b-compact.bat`.

Strata flags gfx1100 as "built for it, not run with this model yet", so these are
the first numbers on this card, not a supported guarantee.

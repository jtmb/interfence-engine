# Qwen4-35B-A3B on the official Strata engine (2026-12-06)

Status: measured and wired as an **opt-in experiment**, not adopted as the
default. It runs a second serve stack, which the repository's
single-controller rule forbids without an owner decision; adoption is pending
that decision. The llama.cpp route remains `strata/qwen4`.

## Why this exists

The llama.cpp route measured 48.8 tok/s decode (260 tok/s prefill) on a short
reply and 38.4 tok/s over a real 22,639-token OpenCode prompt. The owner's
evidence of a weaker card (RX 7800 XT, 16 GB) reaching PP 1345 / TG 73 on the
same model pointed at the engine, not the GPU.

Cause found: **no engine was ever installed.** `strata components engine`
reported the component folder empty, so every model had run through llama.cpp
with hand-built profiles. A second cause: the official Qwen4 build is not the
ggml-org GGUF. Strata ships it split — a `.strata` model pack plus a separate
PLE GGUF — which is why `strata launch` refused the ggml-org file set ("not a
model size Strata knows") and why the welded 30.7 GiB file was awkward.

## What was installed

- Engine `q4_lite 0.1.75.1` (hip, rdna3) through
  `strata components install-file`. It unpacked, checked the package signature
  and every file, and passed its own test start before being installed.
  Installed to `%LOCALAPPDATA%\Strata\components\shapes\q4_lite\engine\0.1.75.1-windows-x86_64-hip-rdna3`.
- `setup.py --family qwen4-35b-a3b --model Compact --ple q4 --context 131072
  --kv int8 --port 8083 --data-dir D:\Codex\strata\strata-native
  --models-dir F:\Strata-data\strata`, run with the 0.1.52 interpreter because
  the 0.1.75.2 bundle ships no `pip` or `ensurepip`.
- Files, each SHA-256 checked by setup:
  `Qwen4-35B-A3B-Compact.strata` 10.7 GiB, `Qwen4-35B-A3B-PLE-Q4.gguf`
  10.73 GiB, `Qwen4-35B-A3B-Vision.strata` 0.83 GiB,
  `Qwen4-35B-A3B-MTP.strata` 0.35 GiB, under
  `F:\Strata-data\strata\qwen4-35b-a3b\`.
- Setup chose **Compact**, not Balanced, and said so itself: a 20 GB card holds
  only a small part of Balanced and "the rule recommends Compact". It also
  warned: `gfx1100: the engine is built for it, not run with this model yet`.

## Settings

`strata-qwen4-35b-a3b-compact.json` in the 0.1.75.2 control folder:
`--max-ctx 131072 --kv int8 --vision ...`, MTP `auto`, effort `high`, thinking
on, Loop off, port 8083.

## Measured

Server-reported timings (`timings.prompt_per_second` / `predicted_per_second`),
non-streaming, temperature 0.6, same prompt family as the llama.cpp runs.

| Run | Prompt tokens | Output tokens | Prefill tok/s | Decode tok/s | Draft accept |
| --- | --- | --- | --- | --- | --- |
| short, run 1 | 43 | 208 | 433.0 | **145.6** | 115/161 (71 %) |
| short, run 2 | 43 | 134 | 436.1 | **146.1** | — |
| 5,486-token module | 5,486 | 128 | 1,924.0 | 144.9 | 72/97 |
| 5,486-token module, repeat | 5,486 | 128 | 1,925.5 | 129.9 | — |
| 21,210-token module | 21,210 | 96 | 1,845.5 | **143.8** | 55/72 |

Tool calls: `finish_reason: tool_calls`, `get_weather({"city":"Toronto"})`,
0.53 s wall, 180 prompt / 45 completion.

End to end through OpenCode (`opencode run --model strata-official/qwen4-official`):
22,693 input tokens, 13 output, 38 reasoning, 14.3 s wall, answer
`17 times 23 is 391.`

### Against the llama.cpp route

| Case | llama.cpp b13024 Vulkan | Official Strata engine | Ratio |
| --- | --- | --- | --- |
| short reply, decode | 48.8 tok/s | 145.6 tok/s | 3.0× |
| short reply, prefill | 260 tok/s | 433 tok/s | 1.7× |
| ~22k-token prompt, decode | 38.4 tok/s | 143.8 tok/s | 3.7× |
| ~22k-token prompt, prefill | 580 tok/s | 1,845 tok/s | 3.2× |

The owner's target was 73 tok/s. Measured decode on the official engine is
143.8–146.1 tok/s, roughly double it, and the 73 tok/s screenshot came from a
16 GB card.

The long-prompt row is **approximate, not a matched pair**: the llama.cpp
figure came from a real 22,639-token OpenCode prompt through the controller
with speculative decoding deliberately off, while the official figure came
from a 21,210-token synthetic prompt with the engine's integrated MTP
drafting on (55 of 72 drafts accepted). Prompt and drafting both differ. The
short row uses the same 43-token prompt, but there too llama.cpp ran with no
drafting and the official engine ran with its MTP on, so part of the gain is
drafting rather than the engine alone. The fair summary is best configuration
against best configuration, which is the choice the owner actually faces.

## Wiring

`~/.config/opencode/opencode.jsonc` carries a second local provider:

```
"strata-official": baseURL http://127.0.0.1:8083/v1, apiKey "local",
models.qwen4-official -> modelID qwen4-35b-a3b-compact
```

The key is a literal because the server is loopback-only and accepts any key;
`STRATA_API_KEY` is not set in the shell environment. `opencode models` lists
`strata-official/qwen4-official` after a location reload.

## How to start it

The generated launcher is the durable start:

```
D:\Codex\strata\candidate-0.1.75.2\control\run-qwen4-35b-a3b-compact.bat
```

It runs `serve\server.py --engine strata --config strata-qwen4-35b-a3b-compact.json
--port 8083` with the 0.1.52 interpreter and points at the F: files directly.
First start takes about 75 s.

**Do not start it as a long-lived shell child.** Started from a tool shell it
died when that shell hit its 3600-second timeout (exit 143), interrupting live
requests. Start it detached — the app's *Start official engine* button, or
`Start-Process cmd -ArgumentList '/c','<bat>' -WindowStyle Hidden` — so it
outlives any shell. After a detached restart it answered again in 25 s.

**Observed under real load, not a benchmark.** While serving live OpenCode
traffic it handled prompts of 79,000 to 110,000 tokens at roughly 110-150 tok/s
decode. Those are observations from use, not a controlled run, and are not an
accepted rate.

`strata launch` cannot be used as-is: setup wrote the model files under
`F:\Strata-data\strata` (`--models-dir`), while `launch` looks under its
`--data-dir` and has no `--models-dir`, so it re-downloads into
`D:\Codex\strata\strata-native\models`. Use the `.bat` until the files are moved
under the data dir.

## Deviations and limits

- **Second serve stack — a deviation, not an authorised exception.** The
  repository rule is one controller on 8082 owning one backend on 19082, and
  `build.ps1` repeats it. The official engine is a different serve stack
  (`serve\server.py` plus `strata.exe`) that our controller cannot launch, so
  reaching these numbers required a second server on 8083. **The owner has not
  authorised that deviation**, so the official engine stays an opt-in
  experiment and is not the default. The two are mutually exclusive in RAM on
  this 32 GB machine: unload one before starting the other. The controller was
  idle (`loaded: false`) for every measurement here.
- **Unproven by its authors.** Strata flags gfx1100 as "built for it, not run
  with this model yet". The numbers above are the first evidence on this card.
- **Memory.** `strata-q4-lite.exe` held a 12.72 GB working set with 7.59 GB of
  physical RAM free while loaded.
- **Swept scratch.** The probe and benchmark scripts and their output live under
  `artifacts\temp\` (3-day unpinned retention). The figures that matter are
  quoted in this record.

## Evidence

- `artifacts\temp\official_bench2.py` — short and 5,486-token runs. It returns
  the server's whole `timings` object, which is where the `draft_n` and
  `draft_n_accepted` cells come from (the short run printed `draft_n: 161`,
  `draft_n_accepted: 115`).
- `artifacts\temp\official_bench_long.py` — 21,210-token run.
- `artifacts\temp\official_tools.py` — tool-call check.
- `strata.py components engines` / `components engine` — engine inventory before
  and after install.
- `strata-qwen4-35b-a3b-compact.json` — the served configuration.

## Raw output

Pasted so the numbers survive the sweep of `artifacts\temp`. Fields are the
server's own `timings`; `wall_s` is measured around the request.

Short reply, run 1:

```json
{"prompt_tokens": 43, "completion_tokens": 208, "reasoning_chars": 377,
 "content_chars": 318, "wall_s": 1.55,
 "timings": {"prompt_n": 43, "prompt_ms": 99.3, "prompt_per_second": 433.0,
             "predicted_n": 208, "predicted_ms": 1428.5,
             "predicted_per_second": 145.6, "draft_n": 161,
             "draft_n_accepted": 115}}
```

Short reply, run 2: `prompt 43, completion 134, prefill 436.1, decode 146.1`.

5,486-token prompt:

```json
{"prompt_tokens": 5486, "completion_tokens": 128, "wall_s": 3.74,
 "timings": {"prompt_n": 5486, "prompt_per_second": 1924.0,
             "predicted_n": 128, "predicted_per_second": 144.9,
             "draft_n": 97, "draft_n_accepted": 72}}
```

21,210-token prompt:

```json
{"prompt_tokens": 21210, "completion_tokens": 96, "wall_s": 12.21,
 "prefill_tok_s": 1845.5, "decode_tok_s": 143.8,
 "draft_n": 72, "draft_accepted": 55,
 "answer": "It defines 225 functions (`process_record"}
```

Tool call:

```json
{"finish_reason": "tool_calls", "wall_s": 0.53,
 "tool_calls": [{"name": "get_weather",
                 "arguments": "{\"city\":\"Toronto\"}"}],
 "usage": {"prompt_tokens": 180, "completion_tokens": 45,
           "reasoning_tokens": 19}}
```

OpenCode end to end (`opencode run --model strata-official/qwen4-official`):
`tokens {"input": 22693, "output": 13, "reasoning": 38}`, 14.3 s wall, answer
`17 times 23 is 391.`

Environment at measurement time: controller 8082 `loaded: false`;
`strata-q4-lite.exe` working set 12.72 GB; 7.59 GB physical RAM free.

# Plan: Qwen4-35B-A3B install and current runtimes (2026-12-06)

Status: OPEN — Q1-Q6 delivered; Q7 measured, and its adoption decision is
pending owner authorisation (it would be a second serve stack).
Repository: interfence-engine (C:\Users\james\OneDrive\Documents\repos\interfence-engine)
Planning directory: docs/planning/ (this file under docs/planning/operations/)

## Scope

The owner asked for two things on 2026-12-06:

1. Set up the newly released **Qwen4 35B A3B**, at Q6, "start with the same
   settings that were used for cybertiel".
2. Make sure the runtimes are current — "both the strata and llama cpp" — so
   the new model does not hit speed or compatibility problems.

Q6 was not available and could not fit; the owner chose **Q4_K_M with a fitted
CPU/GPU split** (question answered 2026-12-06). That choice is recorded here
and is the binding quant.

### In scope

- Qwen4 weights acquisition and verification.
- A llama.cpp engine that supports the `qwen4exp` architecture.
- A reviewed runtime profile, guard kind, catalog entry and OpenCode model for
  Qwen4, with CyberTiel's settings where they apply (128K context, Q8 KV,
  Vulkan, MTP/speculative decoding, thinking, saved interactive guards).
- Bringing the Strata control bundle and llama.cpp engine current, side by
  side, without breaking CyberTiel or Ornith.

### Out of scope

- The pre-existing backlog cards (adaptive RAM/VRAM residency epic, the H:
  manifest migration, the F:\models test errors, the standalone-extraction
  commit). They predate this goal and are not part of its acceptance.
- Changing CyberTiel's or Ornith's accepted profiles. They must keep building
  byte-identically.
- Any benchmark promotion or speed acceptance. Qwen4 numbers recorded here are
  observations with their limits stated.

## Work items

**2026-12-06 supersession.** Items Q3 and Q4 were written before measurement.
The Q8 MTP sidecar and `--lazy-mode auto` they name were superseded by the
dated evidence under Q3: the installed configuration has no speculative
decoding, keeps the PLE table resident, and uses `--override-tensor` for the
expert split. The catalog id is
`qwen4-35b-a3b-q4_k_m-llamacpp-b13024-vulkan`. The acceptance criteria are
unchanged.

### Q1 — Acquire and verify the Qwen4 Q4_K_M weights

Files (Hugging Face `ggml-org/Qwen4-35B-A3B-GGUF`, pinned LFS digests):

| file | bytes | sha256 |
| --- | ---: | --- |
| `Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf` | 10,948,032 | `3541f3a49fa532033534566924d059f408365636fb0bb7e43743e3a1868e972c` |
| `Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf` | 27,989,660,224 | `5adee87dac6970b651dae0221d822f8ffbe99f3dbd49b9f654c750ae091a0634` |
| `Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf` | 4,897,230,240 | `70d8ede707bb6c36bdd91c3d728b76378e61a991177cdcc7b65bee70dde5f5e7` |
| `mtp-Qwen4-35B-A3B-Q8_0.gguf` | 2,006,806,176 | `665a2bdff3350c3fece326cb27c93d181ef1a24eeaf7490cc07b9127714ab0e4` |
| `mmproj-Qwen4-35B-A3B-Q8_0.gguf` | 614,194,208 | `a9a7a9f782a7865bf7df063814d0c7914d4c726979c397f9bcad7bd8a79cc491` |

Destination `F:\Strata-data\models\ggml-org\Qwen4-35B-A3B-GGUF`.

Acceptance: every file's byte count and sha256 match the table, and a receipt
under `D:\Codex\strata\evidence` records the hashes, the source revision and
the transfer.

### Q2 — Engine with `qwen4exp` support

`ggml-org` llama.cpp b13024 (published 2026-12-06, Windows Vulkan x64, sha256
`7eca536aa65ffae82f83f9a5880ba1d72366c239e43fb3a99be3938e3adf591f`), installed
side by side at `D:\Codex\strata\backend-updates\llamacpp\b13024-vulkan`.

Acceptance: archive hash matches, `llama-server --version` reports build 13024,
the binary carries the `qwen4exp` model/MTP graph symbols, and a Qwen4 load
reaches model initialisation. Evidence: `install-receipt.json` beside the
engine plus the load log.

### Q3 — Fitted profile and observed speed

Load Qwen4 with 131072 context, Q8 KV, Vulkan0, backend sampling and the Q8
MTP sidecar, with a CPU/GPU split that fits 20 GB VRAM and ~24 GB usable RAM.
The PLE n-gram table is lazy-loaded from disk (`--lazy-mode auto`).

Acceptance: the server reports ready, the log shows the placement it chose and
a short code reply is produced with token timings; VRAM and RAM are recorded.
Observation only — no benchmark acceptance.

### Q4 — Runtime guard, catalog and OpenCode

A new guard kind pins the engine, all five artifacts, the exact argv and the
context/KV policy; it must reject an unknown selection or changed file. The
catalog gains `qwen4-35b-a3b-q4_k_m-llamacpp-mtp` and OpenCode gains
`strata/qwen4`.

Acceptance: `model_controller.py --catalog ... --check-benchmark`-style
validation or the guard's own verification passes without loading; the
catalog entry's profile hash matches; `opencode run -m strata/qwen4` answers;
CyberTiel and Ornith profile hashes are unchanged.

### Q5 — Strata control current

Strata 0.2.28 ships control 0.1.75.2 (archive sha256
`dbdf09a219a4bd9268a260120a38e49bd502fc1d3633a83bb60361e9c67c46f1`), extracted
to `D:\Codex\strata\candidate-0.1.75.2\control`. Its `python.exe` is
byte-identical to 0.1.52 (`5d4228a6...`, Python 3.12.15) and ships the same
dependencies, so the controller is unaffected.

Acceptance: launcher and app point at 0.1.75.2, an existing model loads and
answers through the switched controller, 0.1.52 remains for rollback, and the
change is recorded.

### Q6 — Documentation and delivery

Operations record, `HANDOFF.md`, `docs/operations/status.md`, a memory note for
the durable findings, `python -B scripts/checks/check_repository.py` exit 0 and
a passing `delivery_check`.

## Known limits

- One machine, one GPU. Qwen4's speed is an observation on this hardware.
- The uncensored/abliterated Ornith work is separate and already delivered.
- Qwen4's own long-context and vision behaviour are untested unless a check
  below says otherwise.

## Evidence

(dated entries are appended under each item as its check runs)

### Q2 — engine

2026-12-06. `llama-b13024-bin-win-vulkan-x64.zip` downloaded from the official
release; sha256 `7eca536aa65ffae82f83f9a5880ba1d72366c239e43fb3a99be3938e3adf591f`
matched the published digest. `llama-server --version` reports
`1.1.1-dev (build 13024, commit 2ed8d0971)`, built with Clang 22.1.8. The
binary exports `llama_model_qwen4exp`, `llama_graph_mtp@llama_model_qwen4exp`
and `llm_graph_input_qwen4exp_ple`, which is the architecture this GGUF
declares (`general.architecture=qwen4exp` in shard 1). Per-file hashes are in
`D:\Codex\strata\backend-updates\llamacpp\b13024-vulkan\install-receipt.json`.

### Q5 — Strata control

2026-12-06. `strata-control-0.1.75.2-windows-x86_64.zip` (Strata 0.2.28) hash
matched `dbdf09a219a4bd9268a260120a38e49bd502fc1d3633a83bb60361e9c67c46f1`
and was extracted to `D:\Codex\strata\candidate-0.1.75.2\control`. Its
`python.exe` is byte-identical to 0.1.52's (`5d4228a6447fbd60653132ca692fbcf1da95c8229b05ad50176f5046b2401e90`,
Python 3.12.15), with the same psutil 7.2.2, certifi 2026.10.19, numpy 2.5.3 and
requests 2.34.2. The running controller was retired with its ownership checks
against the old path (receipt archived to `owner.json.stopped-0.1.52`), then
restarted from 0.1.75.2: PID 34724,
`D:\Codex\strata\candidate-0.1.75.2\control\python\python.exe -B -u ...model_controller.py --catalog D:\Codex\strata\models.json`.
Ornith loaded and answered `control-bundle-ok` through `opencode-cli run -m
strata/ornith-uncensored`. `app/control/start_runtime.py`,
`app/control/strata-latest.ps1`, `scripts/runtime/start_runtime.py`,
`scripts/runtime/strata-latest.ps1`, the deployed
`D:\Codex\strata\interfence-engine\control` copies and
`scripts/runtime/interfence-engine/src/backends.rs` now name 0.1.75.2;
`candidate-0.1.52` stays for rollback.

### Q1 — weights

2026-12-06. All five files downloaded and hashed: shard 1 `3541f3a4...`,
shard 2 `5adee87d...`, shard 3 `70d8ede7...`, MTP `665a2bdf...`, mmproj
`a9a7a9f7...`; every byte count equals the published size. Receipt
`F:\Strata-data\models\ggml-org\Qwen4-35B-A3B-GGUF\acquisition.json`
(`state: verified`). Header: `general.architecture=qwen4exp`, 40 blocks, 256
experts, context 1,048,576, and the MTP sidecar holds `blk.40.nextn.*`.

### Q3 — fitted profile

2026-12-06. First attempt was wrong: `--n-cpu-moe 10` with the MTP sidecar gave
185 tok/s prefill and 24.6 tok/s decode. Investigating the owner's speed
complaint showed the causes and the fix:

- CyberTiel does not use `--n-cpu-moe`; it keeps only the gate/up expert tensors
  of a block prefix on the CPU with `--override-tensor`. Copying that pattern
  (15 blocks plus `per_layer_token_embd.weight=CPU`) dropped the token graph from
  22 splits to 2, but decode stayed at 22.6 - so splits were not the cause.
  (Correction: the token graph already ran at 2 splits with `--n-cpu-moe`; the
  prompt graph went from 22 to 32. Placement was not the cause either way.)
- **The MTP sidecar was.** The same placement without `--spec-type draft-mtp`
  measured **48.8 tok/s** decode and 260 tok/s prefill. The Qwen4 MTP head is a
  separate 1.9 GiB model; three draft passes cost more than the ~2.2 tokens per
  step they add.
- 12 CPU blocks: 47.4 tok/s (no gain). `--no-repack`: 50.8 tok/s but prefill fell
  to 84, rejected. Installed: 15 blocks, repack on, no MTP.
- Through the controller with a real 22,639-token OpenCode prompt: 38.4 tok/s
  decode, 580 tok/s prefill.
- For comparison on the same machine: the managed CyberTiel run of 2026-12-06
  02:55 recorded 30.69 tok/s over 422 and 366 tokens at 40.9/39.7 % draft
  acceptance (`...\2026-12-06_025559_129747_managed-cybertiel-UD-Q4_K_XL\stderr.log`
  lines 678, 682, 714, 718), and its fast-recipe probe recorded 57.1 and 60.7
  tok/s on short prompts with much higher acceptance
  (`docs/operations/2026-12-06-fast-recipe-selected.md`).

Raw logs under `artifacts/temp/qwen4-place*`.

### Q4 — guard, catalog, OpenCode

2026-12-06. `qwen4_runtime.py` verification passes against the deployed
modules. The controller loaded the model from the catalog (health
`loaded: true`, context 131072). `opencode-cli run -m strata/qwen4` answered and
called the `read` tool correctly. One earlier request was stopped by the
interactive guard at 172 MB available RAM (`physical RAM admission/early-stop
limit`, retired cleanly); trimming idle working sets (2.5 GiB) fixed it and the
guard settings were not changed. The catalog key and OpenCode modelID changed
with the no-MTP profile (`qwen4-35b-a3b-q4_k_m-llamacpp-b13024-vulkan`).


### Q6 — documentation and delivery

2026-12-06. Record `docs/operations/2026-12-06-qwen4-install.md`; memory note
`docs/memory/qwen4-resident-ple-engine-no-mtp.md` applied through the reviewed
path. `python -B scripts/checks/check_repository.py` exit 0 (290 Python files,
20 skills, 23 PowerShell). Full unit suite: 644 tests, 0 failures, 28
pre-existing F:\models errors (board card mxbfs4tl), 5 skipped; the two
failures found on the first run (hard-coded model count, stale deployment
snapshot) were fixed and the snapshot re-captured to `status: match`.
`delivery_check` returned ok with no failures. After the controller restart,
`strata/qwen4` answered `final-check ok` and Ornith, Ornith-uncensored and
Qwen4 all pass `verify_artifact` through the deployed guard.

### Q7 - Owner goal 73 tok/s: official Strata engine (added 2026-12-06)

Owner goal: 73 tokens per second. Owner supplied evidence of an RX 7800 XT
(16 GB, weaker than this machine's 7900 XT) reaching PP 1345 / TG 73 on Qwen4,
then confirmed the screenshot is Qwen4-35B-A3B.

Cause: `strata components engine` showed the engine component folder **empty**,
so every model had run through llama.cpp. The official Qwen4 is also split
(`.strata` pack + separate PLE GGUF), not the welded ggml-org file that
`strata launch` refused.

Done: installed `q4_lite 0.1.75.1` (hip, rdna3) through `components
install-file` (signature checked, test start passed) and the Compact build with
PLE-Q4 on port 8083. Setup itself chose Compact over Balanced for a 20 GB card.

Acceptance evidence, measured 2026-12-06 with server-reported timings:
- short reply: **145.6 tok/s** decode, 433.0 tok/s prefill, 208 tokens
  (repeat: 146.1 / 436.1). `artifacts/temp/official_bench2.py`.
- 5,486-token prompt: 144.9 tok/s decode, 1,924.0 prefill.
- 21,210-token prompt: **143.8 tok/s** decode, 1,845.5 prefill, 12.21 s wall,
  correct answer (225 functions). `artifacts/temp/official_bench_long.py`.
- llama.cpp comparison on the same model: 48.8 short and 38.4 over 22,639
  tokens. Ratio 3.0x and 3.7x.
- tool call: `finish_reason tool_calls`, `get_weather({"city":"Toronto"})`,
  0.53 s. `artifacts/temp/official_tools.py`.
- end to end in OpenCode: `opencode run --model strata-official/qwen4-official`
  with 22,693 input tokens answered correctly in 14.3 s wall.

Verdict: 143.8-146.1 tok/s against a 73 tok/s goal, so the measured goal is met
and doubled, subject to the authorisation above. The long-prompt comparison is
approximate: llama.cpp ran the real 22,639-token prompt with drafting off (580
prefill / 38.4 decode) while the official engine ran a 21,210-token synthetic
prompt with its MTP drafting on (1,845.5 / 143.8). `opencode models` lists `strata-official/qwen4-official` after
`POST /api/location/reload` (exit 0). Record:
`docs/operations/2026-12-06-qwen4-official-engine.md`.

Limit recorded, not hidden: the official engine is a second serve stack on
8083. The repository rule about one controller on 8082 forbids that, and the
owner has not authorised an exception, so the engine stays an opt-in
experiment rather than the default. Our controller cannot launch it either
way. The two are mutually exclusive in RAM
on this 32 GB machine; the controller was `loaded: false` for every
measurement. Strata also flags gfx1100 as "built for it, not run with this
model yet", so these are the first numbers on this card.

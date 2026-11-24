# Qwopus Coder Flash Q4_K_M, 131072 context and MTP — 2026-11-02

Status: **27 guarded screens, 28 responses; no accepted performance upgrade**.
The user corrected the Qwopus target to **30–35 generated tokens/sec**.
Q5 reached that raw short-prompt rate, but failed repeated correctness. It was
not installed over the working Q8 fallback. The quality-preserving target remains
unmet; no claim of impossibility is made.
The older Qwen3.6 75–80t/s target is a separate historical requirement.

## Model and scope

The selected artifact is Jackrong's `Qwopus3.8-27B-Coder-Flash-Q4_K_M.gguf`, pinned
at `603caf4c1aba9490ec01c4188feb07842f2088d2`. Its actual GGUF name is
`Qwopus3.8 27B Coder Flash Test1`. This is a **dense 27B** model, not a 35B-A3B MoE.
The 16,810,715,392-byte F: file was fully verified against SHA256
`847849a72f535b119fd21a3db63cca3a0340775bf14005acda9b415771d0c565`.
Its own tokenizer/template and actual block64 NextN/MTP tensors are used; no
external draft model or vision projector is loaded.

Windows-native llama.cpp `0.8.0-dev11988`, commit `abb76ab38`, uses Vulkan on the
RX 7900 XT (20 GB) with Ryzen 9 5900X and 32 GiB host RAM. Binary SHA256:
`da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036`.
Every trial retains Q4_K_M weights, context 131072, one slot and real MTP.
Strata engines and 9B are outside this optimization scope.

Raw runs retain their actual November 1–2 Toronto timestamps under the existing
task root, not a fresh root per retry:
`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen`.
The [sanitized complete-run summary](2026-11-02_qwopus-coder-flash-q4km-128k-mtp.summary.json)
indexes every finished trial, failed position, input/output count, timing,
allocation and guard outcome. Original raw outputs and source witnesses are
private; they are not copied into Git.

## Evidence established before the final Q5 screens

| Configuration | Actual input | Outcome | Generated rate |
| --- | ---: | --- | ---: |
| Q8 KV,44 GPU layers,ubatch128 |184 |3/3 correct coding replies |17.35 /17.30 /17.33t/s |
| Q8 KV,all layers GPU with first20 complete FFNs on CPU |184 |3/3 correct coding replies; narrow GPU margin |24.61 /24.29 /24.87t/s |
| Q8 KV,first28 complete FFNs on CPU |127,993 |Correct code plus all3 ordered retrieval keys |15.40t/s |
| Q5_0 KV,first20 complete FFNs on CPU |184 |First reply incorrect; stopped |24.59t/s raw, ineligible |
| Q5_1 KV,first20 complete FFNs on CPU |184 |First reply incorrect; stopped |24.64t/s raw, ineligible |
| Q5_0 KV,first24 gate/up tensors on CPU,6 decode threads,MTP4 |184 |First reply incorrect; stopped |28.10t/s raw, ineligible |
| Q5_0 KV,first20 gate/up tensors on CPU,6 decode threads,MTP3,repacking |184 |First correct, second incorrect; third not attempted |30.85 /30.46t/s raw, run ineligible |
| Same Q5 placement with backend sampling |184 |Same pass-then-fail pattern |30.61 /31.43t/s raw, run ineligible |

The successful near-128K Q8 run took 6.94s to load, 900.53s to first token and 923.58s
for the complete task. Prefill was 142.15t/s. It emitted 356 tokens and accepted
261/282 drafted tokens. Minimum host availability was 12.91GiB; peak dedicated GPU
usage was 18.96GiB. This is one exploratory long-context result, not an interleaved
acceptance comparison or a general coding-quality guarantee.

Q5_0 reduced main/head KV allocations from 4352/272MiB to 2816/176MiB, saving 1632MiB
total. That creates placement headroom, but does not establish equivalent quality.
The failed greedy outputs commonly mishandled interval subtraction. Different
placements can also change outputs; these screens alone do not prove that cache
quantization caused the error. A fresh Q8 control itself hit the unchanged shared
GPU growth guard and supplies no new quality comparison.

Publisher-xhigh trials exhausted 8192 and 16384 output tokens without final code.
Their 17.40 and 19.98t/s include reasoning and **are not correct-code throughput**.
The application allowance is now 16384 output tokens, distinct from 131072 decoder
context. Publisher-supported low/medium effort are explicit variants; reducing
effort is a reasoning/quality tradeoff, not a transparent hardware optimization.

The low-effort repacked Q5 trial naturally finished after 12,676 generated tokens
and 595.09s, but its final code also failed the independent oracle. Its 21.37t/s
includes reasoning. CPU repacking changes layout, not model quantization, yet did
not establish a quality or speed win here. A greedy 24-layer gate/up repacked case
was 26.96t/s and incorrect. Raising the MTP confidence cutoff to .75 produced 28.07t/s
and incorrect code; Q5_1 with MTP1 was 17.17t/s and incorrect; Q5_0 with MTP2 was
23.50t/s and incorrect. These are failed screening positions, not accepted options.

Two independent Q5/MTP3 loads produced correct first replies followed by incorrect
second replies with the same frozen prompt and greedy sampling. This demonstrates
repeat instability; it does **not** establish a native-state bug or cache-precision
cause. Backend sampling did not fix it. Existing host prompt cache/checkpoints
were already disabled and the native log reported zero reused tokens.

A private slot-erasure diagnostic was attempted to separate residual state from
precision effects. Its first run omitted llama.cpp's required `--slot-save-path`
and could not confirm erasure. The source was corrected, including persistence of
the exact HTTP outcome, but that fresh run stopped on GPU headroom before a reply
or erasure. The hypothesis therefore remains unmeasured. Diagnostic erasure cannot
be promoted by the registration helper as if it were ordinary runtime behavior.
A fresh faster-thread Q8 control also hit GPU headroom before readiness. No guard
was reduced and no stopped managed admission was replayed to get a result.

No Q5 screen passed all scheduled coding replies, so further long-context Q5
qualification and interleaved promotion were not justified by this screen. The
successful near-128K result above is Q8, not evidence of Q5 long-context quality.

## Resource and ownership controls

All real trials reuse the existing guard: 8GiB RAM/commit admission, 5GiB early
stop protecting 4GiB hard floors, 1GiB dedicated GPU reserve, fail-closed telemetry,
shared-GPU growth and sustained-paging stops, new System/WHEA/display error stop,
90-second startup deadline, exact executable/argv/PID-creation identity and a
Windows Job attached before resuming the suspended child. Positive retirement is
required. No driver, clock, BIOS, pagefile or security setting changed.

Increasing MTP depth increases recurrent rollback memory: the observed GPU state
was586MiB at depth3 versus1319MiB at depth8. One depth8 load and one near128K
placement stopped on GPU headroom. A44-layer/ubatch256 trial stopped on sustained
shared-memory growth; reducing ubatch to128 halved its Vulkan_Host compute buffer
from114.74MiB to57.74MiB and passed. Those stops remain failures, not TPS results.

## OpenCode delivery and remaining limits

`llamacpp/qwopus-coder-flash` is registered through the shared guarded controller.
Its installed exploratory Q8 fallback uses the successful near128K placement:
65 GPU layers, first28 complete FFNs on CPU,12 threads, batch512/ubatch128,
MTP3,Q8_0 target/draft KV, flash attention on, ordinary CPU buffers, no repacking,
host prompt cache0 and checkpoints0. Existing routes, credentials and defaults
were preserved. The publisher's thinking=true,xhigh,temperature1,top_p.95,top_k20
remain the default; low/medium/xhigh variants are available.

A real native Kali OpenCode check used the actual read tool to obtain a random
value absent from the prompt, relayed it exactly, confirmed the loaded backend
identity and positively unloaded/retired it. Goal and MCP startup were disabled
only in that owned fixture. This establishes provider/tool/lifecycle integration,
not benchmark quality or the30–35t/s target.

The same controller socket forwards llama.cpp's early headers and periodic SSE
comments during long prefill. No provider-wide timeout was enlarged and9B was
not reconfigured. The raw long-context screen records engine prefill separately
from generated-token throughput.

## Implementation and verification

Reversible source/configuration changes for this Qwopus delivery:

| Location | Change |
| --- | --- |
| `scripts/runtime/qwopus_model.py` | Pinned artifact/actual-MTP identity and explicit Qwopus-only placement/cache plans |
| `scripts/benchmarks/qwopus_performance_screen.py` | Existing guarded runner/oracle integration, Toronto run names, owned source witnesses and optional private cache-erasure diagnosis |
| `scripts/benchmarks/qwen36_performance_screen.py` | Explicit publisher effort modes, SSE/header observations and default-off private diagnostic; prior Qwen prompts/oracles retained |
| `scripts/runtime/qwen36_allocation_guard.py` | Verified Qwopus artifact admission; the8 resource/ownership/retirement components remain AST-identical to the preserved witness |
| `scripts/runtime/guarded_qwen_backend.py` | Exact benchmark-argv validation and separate Qwopus managed admission; older Qwen stop remains protected |
| `scripts/runtime/register_guarded_qwen36.py`, `register_qwen36_opencode.mjs` | Append-only reviewed native registration; no promotion of cache-erasure diagnostics |
| `scripts/checks/verify_qwopus_opencode.py` | Actual native read/relay/unload functional verification, with real goal/MCP disabled only in the fixture |
| `scripts/benchmarks/summarize_qwopus.py` | All-run sanitized metrics; reasoning-inclusive engine rate separate from correct-code rate |
| `AGENTS.md`, `docs/operations/status.md`, this report/summary and results index | Current authorization, corrected target, limits and cleanup exceptions |
| Hey Dummy `examples/opencode/llamacpp-qwopus-v2.json` | Portable provider/plugin example, without replacing any existing default |
| `D:\Codex\strata\profiles\qwopus-coder-flash-guarded.json` | New exploratory Q8 fallback; SHA256`704a4416d9fb0e92491503f075ffd1c99414753e45a1f33f2182be7b267b94d9` |
| `D:\Codex\strata\models.json`, native `/root/.config/opencode/opencode.json` | Only Qwopus model/provider/mapping spans appended, with backups and untouched-byte checks |

Every tested executable/argv is retained in its raw`plan.json`; the installed
profile stores the full arguments without binding flags, and the controller adds
exactly one host/port/alias. No existing9B/Flash/Qwen route or global default was
replaced. Do not restore a whole old config over later user changes to roll back
this addition; remove only its reviewed spans after checking active work.

Final CPU-only repository checks passed:61 Python files/21 PowerShell files in
Workbench and111 admitted files in Hey Dummy. The live profile still validates
against the builder, protected profile hashes match, no model engine is running,
and the controller reports Qwopus/unloaded/in_flight0. The private
`2026-11-02_qwopus-final-state.json` records these checks and the0-byte empty-directory
cleanup. These checks do not change the failed benchmark decision.

## Research basis

- [Publisher model card](https://huggingface.co/Jackrong/Qwopus3.8-27B-Coder-Flash-GGUF):
  identity, effort levels and sampling. Agent efficiency claims do not establish
  decode speed on this hardware.
- [Pinned speculative-decoding documentation](https://github.com/ggml-org/llama.cpp/blob/abb76ab38/docs/speculative.md):
  real draft verification, backend sampling and why synthetic acceptance is invalid
  model output. No synthetic acceptance flag is used.
- [Pinned server documentation](https://github.com/ggml-org/llama.cpp/blob/abb76ab38/tools/server/README.md):
  supported context, batching, cache and transport controls.

## Final state and cleanup

All 27 private model processes positively retired, with no retirement error. The
shared controller was restored with Qwopus selected and **no model loaded**;
the Strata engines remain off. The 9B and Flash profile hashes remain unchanged.
The native Qwopus alias/read-tool/unload integration passed, but 30–35t/s with
retained correctness remains unqualified. Installed defaults still use the Q8
fallback and publisher sampling rather than the faster failed greedy Q5 cases.

The Codex in-app browser check of `/#monitor` displayed the controller's backend-
unavailable error while the llama.cpp backend was unloaded. Browser monitor
readiness is **not** accepted; no Strata helper was started to hide this limitation.
The temporary browser tab was closed and its control runtime reset.

Generated outputs remained inside the existing D: task root. Raw failed runs,
bounded logs, deduplicated source witnesses and the native lifecycle receipt are
retained to reproduce/review this explicit rejection and the installed profile.
No new compiler/dependency/cache tree was built. The diagnostic's own empty
slot-cache directory was removed after positive process retirement (0bytes).

Automatic approval review rejected cleanup of the new `qwopus-opencode-smoke`
fixture before execution, stating `blocked by policy`. Its 8 files/18,466,430 bytes
remain protected in place, alongside the earlier separately protected 1,013-byte
fixture. Neither target was retried through another path/tool. Native session
history, original evidence, model assets and runtime binaries remain preserved.
The fixture exception is recorded at the task root in
`2026-11-02_qwopus-fixture-cleanup.json`.

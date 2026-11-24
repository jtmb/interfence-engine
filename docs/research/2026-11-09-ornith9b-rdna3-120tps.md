# Ornith Q8 on RDNA3: research toward120TPS

The later [correctness audit and quality-preserving plan](2026-11-10-ornith-correctness-quality-preserving-plan.md)
reproduces the saved algorithm failures CPU-only and reviews current primary
sources. It corrects two overbroad possible remedies: a source-F32 graph hint
does not by itself prove F32 operands in every Vulkan path, and the closed,
unmerged FA packing patch is not a validated universal fix. No new inference.

## Scope and current evidence

The owner explicitly requested research, continued investigation and120TPS.
Preserve Ornith Q8_0,131072 configured context, target/draft Q8 caches, thinking,
all workloads and every resource/ownership guard. No quantization, CPU tuning,
driver changes or app pauses are a substitute for a GPU-path improvement.

Seventeen prior speed pilots remain retired. Best correct unpaired observation
is85.46TPS;108.44 raw TPS completed with incorrect code. No120TPS qualification
exists. The seven-profile public picker must not refill with test entries.

## What upstream evidence does and does not establish

| Lead | Observed upstream evidence | Decision for this host |
| --- | --- | --- |
| [Quantized speculative batch variance, issue25618](https://github.com/ggml-org/llama.cpp/issues/25618) | Vulkan reports include Ornith9B; later reports include Q8 targets and other backends. CUDA fixes and CPU work do not constitute a released Vulkan fix. | A credible quality risk, **not proof of our failures' cause**. Our target is stochastic at temperature0.6; different output bytes alone do not establish a bug. Preserve complete coding/tool checks. |
| [Small-N split-K, PR30146](https://github.com/ggml-org/llama.cpp/pull/30146) | RDNA3 gains primarily at verification widths beyond the matrix-vector path; draft-max3 was within noise. | Already included in our b12177; not a new candidate or reason to replay it. |
| [Flash-attention query folding, PR30190](https://github.com/ggml-org/llama.cpp/pull/30190) | Open/WIP; about5.7% shorter speculative steps on W7800 at32K, with unresolved numerical changes. | Neither a Windows7900XT result nor a quality-neutral patch. Our short trace shows little FA time; low priority. |
| [KV-only MTP catch-up, PR31750](https://github.com/ggml-org/llama.cpp/pull/31750) | Open; about2.2% shorter speculative steps on W7800/Qwen27B at131K, including Q8-state tests. | Relevant mechanism, unlikely to close our short-input gap by itself. |
| [One-sync sampling, PR30196](https://github.com/ggml-org/llama.cpp/pull/30196) | Open; about2.6% on Qwen27B MTP in a CUDA/Blackwell coding screen. | Useful secondary candidate, not measured RDNA3 evidence. |
| [Draft-vocabulary subset, PR31031](https://github.com/ggml-org/llama.cpp/pull/31031) | Open; copies selected head rows in their original quantization, uses them only in the draft context, and retains the full target head. Published coding gains about7–9% on other models/GPUs, with possible multilingual regressions in acceptance. | Strongest newly measured local target; build an isolated candidate and independently test native correctness/coverage. Do not accept the author's losslessness claim without verification. |
| [Backend sampling with reasoning budgets, PR25919](https://github.com/ggml-org/llama.cpp/pull/25919) | Open; three-file patch exposes forced reasoning-end tokens and overrides backend selections, retaining the grammar incompatibility. Author reports about5% improvement and no regressions in a Humaneval+ matrix. Reviewed head`067b416473039ec76e7196ee19727b5ac1b85b21`, base`178a6c44937154dc4c4eff0d166f4a044c4fceba`. | Addresses our demonstrated budget/GPU-sampler conflict, but has not been incorporated or host-qualified. Forced-token/MTP consistency and candidate/logprob handling need native tests; author results are not local acceptance. |
| [Native Windows ROCm](https://rocm.docs.amd.com/projects/ai-ecosystem/en/latest/inference/llamacpp.html) | AMD lists RX7900XT/gfx1100 and points to portable [Lemonade builds](https://github.com/lemonade-sdk/llamacpp-rocm/releases/tag/b1372) with bundled runtime. b1372 gfx110X is530,911,618 bytes, published SHA-25648ba544e013ff484c689a0affdede60e559e320e9a7ff31ab96e30d7e6dc12f9. | A materially different GPU backend without a global SDK install. Its qualification record says **hardware_validated:false for gfx110X**; no compatibility, correctness or120TPS claim, and not downloaded in this investigation. |

The [hipEngine developer's RDNA3 guide](https://github.com/shisa-ai/hipEngine/blob/main/docs/RDNA3-TUNING-GUIDE.md)
supports measuring production operation/shape costs and bounding the prize before
building. Linux Strix Halo, CUDA, lower-bit quants, synthetic token loops and
different-card estimates are not measurements on this Windows7900XT/Q8 workload.

## New native GPU trace: useful but guard-stopped

One **diagnostic**, not another speed qualification, used the exact MSVC b12177,
MTP3/greedy draft/u128/automatic GPU kernels, unchanged frozen request and target
sampling. Process-scoped`GGML_VK_PERF_LOGGER=1` and frequency128 collect native
timestamps; their additional waits/serialization invalidate TPS comparisons.

The sustained shared-GPU-growth guard stopped it after2,375 generated tokens.
No complete answer exists. The engine/action/telemetry workers positively retired,
and later verification found idle/unloaded, zero requests and no19082 listener.
Do not repeat it unchanged or weaken the shared-growth guard.

Offline analysis of32 complete printed timing frames found:

| Instrumented operation family | Share of printed GPU time |
| --- | ---: |
| Matrix/vector products |82.39% |
| Flash attention |2.20% |
| Gated DeltaNet recurrence |1.02% |
| Sampling-related operations |0.82% |
| Other operations |13.58% |

The single-row Q8 head shape`m=248320,n=1,k=4096` accounts for18.78%; the
four-row head shape for6.44%. Most single-row head calls are draft generation;
this grouping does not prove every such call belongs to the draft. The largest
individual matrix shape is`m=12288,n=4,k=4096`, at23.65%.

These are **instrumented partial-trace shares**, not uninstrumented request-wall
fractions, causal attribution or speed estimates. They point toward Q8 GEMV and
draft-head traffic, not blind FA tuning or further draft-depth sweeps.

An idealized75% reduction of a19% component would save about14% of measured work;
that is a prize bound, not a predicted120TPS outcome. It cannot by itself turn
the best correct85.46TPS observation into120TPS. Quality and sampling-path
compatibility remain independent gates.

Private trace:
`D:\Codex\strata\benchmarks\2026-11-09\2026-11-09_212057_ornith9b-gpu-operation-profile-640878`.
Offline evidence:
`model-setup\2026-11-09-agentic9b\gpu-profile-v1\partial-gpu-profile-analysis.json`.
Original guard failure and diagnostic summary remain unchanged.

## Draft-head build and independent inputs

`build_ornith_draft_vocab.py` pins upstream
`6c01da6278ab6c69ed67d9124806b50d2b299ba7` and the reviewed16-file PR delta
`52c9bad94678485e82362331cb62b4f71fd3f0e6`→
`632d8e3106d867de7775a59322c19312b4ff476d`. Every source-archive blob is checked
against the immutable upstream Git inventory before extraction. The patch changes
no GGML/Vulkan kernel sources or local frozen verifiers.

The build reuses only a separately hash-verified copy of the exact existing
Vulkan backend. The other native components build from the same base commit.
No Vulkan SDK, driver update, global backend activation or model download is
needed. Shared-library ABI and native GPU correctness still need guarded testing.

Generated files stay under
`D:\Codex\strata\model-setup\2026-11-09-agentic9b\draft-vocab-build-v1`, with a
3GiB declared peak and15GiB C:/D: storage floors. Source staging first hit
Windows MAX_PATH in the disabled frontend subtree. Its failure receipt and partial
tree remain intact. Recovery reverified the cached archive, preserved existing
files, skipped long frontend source writes, and applied the pinned patch cleanly.
The initial native build then exposed missing short UI header templates, not a
draft-head compiler error. After restoring only their pinned blobs, upstream's
Windows/shared configuration omitted`test-sampling` and`test-reasoning-budget`;
their missing targets were recorded, not called passing tests. The supported
server/tokenizer/draft-vocabulary targets built, native synthetic CPU
`test-draft-vocab` passed, and CLI help exposed`--spec-draft-vocab`.

All three failure stages remain separately recorded. Final build evidence is
`draft-vocab-build-v1/build-receipt.native-checks.json`. Nine runtime files were
independently copied into`backend-updates/llamacpp/b12177-vsub`; executable
SHA-256`2921f9bf94813dc7bbe9a8c385d54ec93523830db92e56c19c020a9ae7a886ef`,
bundle SHA-256`4667b9081d89a7ceb747f694778cd16f066b48ca5b47751cc418f7206b38b1e6`.

`prepare_ornith_draft_vocab.py` used only explicitly allowlisted installed Python
stdlib files, not evaluation prompts/answers/verifiers. Its frozen65536-ID list
retains CONTROL/USER_DEFINED/EOG proposals and covers99.4020% of held-out stdlib
tokens. That is not broad-language or evaluation coverage. List SHA-256:
`9d460d0db9f8832b215f67ec4d76ecea799202febfb0cda9fa0cf771e44068e6`.
Inputs and source-file hashes are retained under`draft-vocab-inputs-v1`.

Before any speed trial: require CPU native row-copy tests, precise binary/dependency
hashes, a vocabulary list frozen from independent non-evaluation text, full target
head retention and an explicit private profile. Never derive the token list from
our frozen answers/oracle or remove unlisted tokens from target verification.
Then require one complete correct pilot before fresh matched qualification toward
120TPS. Instrumented timings and a successful build cannot satisfy that goal.

## Private deployment, rejected GPU discovery, and narrow linkage repair

The initial reduced-head deployment was
`D:\Codex\strata\runtime\ornith9b-draft-vocab-2026-11-09`; the reduced-head
candidate and exact MSVC/MTP3/greedy/u128 control were added privately. Public
discovery remains seven, with41 private benchmark entries. Only
`agentic9b_runtime.py` changed in the16-file source snapshot. The launcher gained a
tested health check for known private controller IDs, fixing the post-unload
public/private mismatch. Public startup choices and authentication/PID/busy/
retirement checks remain unchanged; its original bytes are backed up privately.

The first candidate load was **rejected before process launch/inference**:
`Vulkan0 cannot be matched to the monitored RX7900XT`. Its arm has no timing rows,
`retired:null`,`guard_clean:null`, and no guard report because preflight failed
before allocating a guarded session output. Preserve the original harness's
secondary retirement-path error too; absence of a report is not clean retirement.
The original failure remains at
`benchmarks/2026-11-09/2026-11-09_220845_ornith9b-q8-mtp3-gpu-sampling-b12177-vsub-above120tps-ae8132`.

Subsequent authenticated inspection confirmed idle/unloaded, zero requests,
no19082 listener and no model process. Device-only discovery returned`(none)`
for the custom build while the MSVC control returned the correct RX7900XT.
Windows loaded the copied Vulkan DLL successfully. Its exports contain
`ggml_backend_vk_reg` but **not**`ggml_backend_init`; an explicit registry probe
reported`failed to find ggml_backend_init`. This establishes a linked-backend /
dynamic-plugin mismatch, not a missing driver, insufficient VRAM or bad adapter
regex. The GPU identity guard correctly refused it.

`build_ornith_linked_vulkan.py` repairs only this demonstrated mismatch using a
generated import library and CMake hook enabling upstream's existing linked
registration branch. It preserves the rejected package, all kernels/source
blobs and failures; no model/driver/guard changes. Strict RX7900XT enumeration and
synthetic CPU tests passed. Only`ggml.dll` differs from the rejected bundle.
Linked bundle SHA-256:
`5a74465e157f626f5f7376d75507a895c006fa3ceb661d832a347ca2b71aecc8`.

Its real load stopped before inference at the unchanged**256MiB shared-GPU
growth hard limit**. The final sample was313.09MiB above baseline; native logs
reached draft KV allocation, but no subset-copy completion. Engine/telemetry
retired, no action worker started, and later inspection found no model process,
19082 listener or request. Target GPU sampler initialized without disable warnings;
no completed inference, rate or matched control exists. Preserve the failure:
`benchmarks/2026-11-09/2026-11-09_222122_ornith9b-q8-mtp3-gpu-sampling-b12177-vsub-linked-above120tps-ecfe10`.

### Bounded copy-staging repair

The upstream initializer reads entire contiguous runs and uploads the whole
65536-row Q8 head (272MiB) in one call. Vulkan readback allocates host staging
equal to a requested transfer. This is a concrete pressure mechanism consistent
with the stop, not proof that every byte of the global shared delta is ours.

`build_ornith_chunked_vocab.py` bounds both transfer directions to8MiB, retaining
complete stored rows/source IDs/destination offsets without conversion. Target,
full head, selected list, Q8 bytes, kernels and guards stay intact. An enlarged
synthetic CPU fixture crosses chunk boundaries and passes native full-vs-subset
logit/EOG/fallback checks. This is F32 synthetic evidence, not GPU/Q8 acceptance.
The two-file source delta/hashes remain under`draft-vocab-chunked-build-v1`.
Chunked bundle SHA-256:
`a1f40197867349baf67cd4de1f7010d6bbfb87852a38c5bf2827c4aa4d04b3b7`.

Current16-file deployment is
`D:\Codex\strata\runtime\ornith9b-draft-vocab-chunked-2026-11-09`;
only`agentic9b_runtime.py` changed. The private chunked candidate retains all
previous profile arguments. Public map/default/weights remain unchanged: seven
advertised owned/native profiles and43 private benchmarks. The public map also
retains eight excluded historical LM Studio entries, so raw map length15 is not
15 visible choices. The inspection receipt's`public_profiles:15` counts map
entries, not advertised profiles; do not mistake that label for a picker regression.

The chunked pilot loaded in8.375s, confirmed65536/248320 native copied rows and
actual GPU sampling, and passed the memory guard (peak shared growth92.645MiB).
It reached130.0597 raw TPS, with5488/8108 draft tokens accepted, but exhausted8192
reasoning tokens with no final answer. All workers retired; subsequent read-only
verification found idle/unloaded and no backend process/listener. Reject it; no
controls or promotion. There are now18 retired speed pilots, plus the diagnostic
and two custom-runtime load failures. See [the reduced-head result](../benchmarks/results/2026-11-09_ornith9b-reduced-draft-head.md).

### GPU-compatible positive thinking budget

`build_ornith_gpu_budget.py` applies the reviewed three-file PR25919 delta onto
the linked/chunked build. The PR's displayed base`178a6c4` is six commits past its
actual merge base`7d56da7e546f54fb1fa54ef2bc9ad9a872860ab0`; an initial preparation
correctly refused that diverged comparison before source edits. Its receipt stays
in`draft-vocab-gpu-budget-build-v1`. The corrected one-commit delta applies cleanly;
successful build/commands/native checks are in`draft-vocab-gpu-budget-build-v2`.

Native upstream reasoning-budget tests and a separate forced-token/counting/clone/
reset CPU test both passed, with linked GPU registration disabled only for these
synthetic tests. Device enumeration passed afterward. This does not yet prove
GPU sampling, MTP and budget exhaustion work together during real generation.

Budget patch SHA-256:
`4e8044c2b23b2c5f73a1087f28556710722b409a199cac078f6fb0c7dae9d6db`.
Budget engine executable SHA-256:
`6e97e18219f7fcc68d54c8809a53ce0dda9a4d09384dd1bfc0c5e9403ee709c4`;
bundle SHA-256:
`0cebce4cd0172c43b40aff96c47b3b457d9f03d0a72bced3f9500ef8e7b4cd86`.

Current16-file controller deployment:
`D:\Codex\strata\runtime\ornith9b-draft-vocab-gpu-budget-2026-11-09`.
Only`agentic9b_runtime.py` changed; two private profiles use the same exact native
binary, differing only by the draft-subset flag. Public profiles/default/weights
remain unchanged;45 private entries. The declared comparison uses4096 positive
thinking tokens within the unchanged8192 total cap, same stochastic sampling and
seed, full versus reduced draft head. No thinking-off or CPU tuning.

A4096-budget screen finished naturally at127.1860 raw TPS,4328 tokens, but failed
the frozen subtraction oracle. GPU/subset evidence and all guard/worker-retirement
checks passed. No controls/promotion. Inspecting the final code found concrete
overlap/cut-accumulation errors; its reasoning cutoff interrupted a boundary audit.
The distinct6144-budget screen also finished naturally at128.1912 raw TPS/6383
tokens but failed normalization with reversed subtraction pieces. Both guards and
full worker retirement passed. There are20 retired speed pilots; no controls,
unchanged retry or promotion. Further blind budget/depth sweeps are not justified.
Matching controls still require a complete independently correct120TPS pilot. Native
forced-override DEBUG lines were not printed at the selected verbosity; a recorded
zero count is unobserved evidence, not proof of an ignored budget. Require GPU-sampler and
subset evidence, actual budget behavior, every scheduled correct natural answer,
matched >=5% improvement, every candidate >=120TPS and clean retirement. Raw
130TPS truncated /127–128TPS incorrect answers are not acceptance. Final read-only
verification confirmed all16 deployed source hashes, dependency/weight/list/profile
pins, seven advertised profiles, unchanged public map/default,45 private entries,
idle/unloaded controller and no backend process/listener. Preserve all failures.

Last aggregate CPU verification:166 pass/one deliberate ownership skip
(167 scheduled). Repository checks passed102 Python files,
20 skills and22 PowerShell files. These do not establish native model quality,
120TPS, interactive acceptance or ordinary client rollout.

## Subsequent owner retry and accuracy isolation

The owner explicitly requested"ok try now". A fresh6144 subset retry reached
140.6967 raw TPS but reproduced the prior wrong code and reasoning byte for byte.
Two new accuracy candidates then tested full draft vocabulary (121.7456TPS,
wrong subtraction) and CPU target token sampling with the reduced GPU head
(130.7607TPS, byte-identical wrong reasoning/code). All natural answers failed the
unchanged oracle and all three arms retired cleanly. Neither pruning nor GPU
token selection alone explains the failure. No seed, prompt, oracle, output-cap,
model/cache quantization, CPU-placement/thread or workload change was used.

A separately declared same-binary no-speculative reference was stopped by the
unchanged sustained shared-GPU-growth guard after2159 tokens. No final answer or
correctness conclusion exists; do not use its partial44.82TPS as a baseline.
All workers retired. Latest authenticated verification found no model process or
19082 listener, idle/unloaded, all16 deployed hashes/pins intact, seven advertised
profiles/public map/default unchanged and48 private entries. Current deployment:
`D:\Codex\strata\runtime\ornith9b-no-spec-reference-2026-11-09`.
There are23 retired speed pilots, two separate diagnostics and two custom load
failures. Best independently correct unpaired rate remains85.4554TPS; no matched
qualification or default/client promotion. Latest CPU suite168 pass/one deliberate
skip (169 scheduled), repository102Python/20skills/22PowerShell pass.

### Remaining GPU-fidelity lead, not an implemented fix

In the pinned Vulkan source,`ggml_vk_src1_prec_allows_q8` accepts Q8 activation
quantization for undefined/Q8/Q4 source precision and rejects it for F32/F16/BF16.
`ggml_vk_get_mul_mat_mat_f16acc` separately honors accumulation precision.
The graph's`build_lora_mm` already applies per-source policy, including copied
draft-head rows. Explicit higher-precision activations/accumulation could therefore
test batch-numerics without reducing Q8 weights/caches or rebuilding shader kernels.
It has not been implemented or measured; no claim that it fixes correctness or
preserves120TPS. This differs from the spent global MMQ override, which stays
rejected. Inspect and pin scope/precision evidence before a new GPU experiment;
do not replay the stopped reference or perform blind seed/depth/budget sweeps.

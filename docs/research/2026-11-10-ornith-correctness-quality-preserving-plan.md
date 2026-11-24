# Ornith incorrect-code investigation: evidence and quality-preserving plan

Date:2026-11-10. **Research/offline CPU execution only. No new model load,
inference, benchmark, engine build, service restart or configuration change.**

## Conclusion and recommended order

The fast answers have **proven algorithm defects**, not merely a strict-format
failure or an unexplained oracle rejection. Their generation-time cause remains
unknown. Neither the full-head failure nor CPU target sampling establishes that
MTP, GPU arithmetic, reasoning budgets or the model itself is innocent/guilty.

Recommended path:

1. Keep the frozen test unchanged; use the new offline counterexamples to describe
   the defects and validate the checker. This stage is completed below.
2. Before another speed trial, isolate target forward/state fidelity and forced
   reasoning-end behavior with a predeclared, separately authorized diagnostic.
   Diagnose the **first differing tensor/token**, not the final answer's plausibility.
3. If a numerical boundary is demonstrated, implement the narrowest invariant
   GPU path while preserving stored Q8 weights/caches and consistent single-/multi-row
   math. Higher precision alone is not a sufficient invariance guarantee.
4. Independently qualify real test-driven tool use and final formatting. Passing
   after tool feedback is useful agent quality, but is **not** a first-answer
   frozen-speed pass. Never silently patch generated answers into acceptance.
5. Only after complete correctness, run the existing matched speed qualification.
   **No quality-preserving120TPS remedy has yet been validated.**

## 1. Frozen prompt versus oracle: completed audit

Source: `scripts/benchmarks/experiment.py:76–82`,
`qwen36_performance_screen.py:6`, and
`verifiers/verify_intervals_v2.py:18–28`.

The request explicitly requires lists of integer pairs with ordered endpoints,
half-open subtraction, all cuts applied, sorted/disjoint/nonempty results,
nonmutation and no point enumeration. Its SHA-256 remains:
`ec4047cb2042feb1bdea216f07e4b9dadd208ae26ac950d9e908ee68f3fc7d85`.

| Contract | Frozen assertion | Audit assessment |
| --- | --- | --- |
| Merge overlapping/touching pairs, sort, retain tuples | Exact comparison with sorted interval-union reference | Consistent; the merge reference retains singleton pairs. The merge endpoint convention is less explicit than subtraction's. |
| Half-open integer subtraction after **all** cuts | Integer-cell union difference | Correct set semantics for integer endpoints; no continuous/integer mismatch here. |
| Nonempty, ordered, disjoint output | `lo < hi` and adjacent `end <= next_start` | Necessary: reversed output can have an empty `range()` and evade a cell-only check. Touching half-open pieces are disjoint, so adjacency is allowed. |
| Nonmutation | Original input lists compared after both calls | Inputs contain immutable tuples; shallow copies suffice for these fixtures. |
| No endpoint enumeration | Endpoint magnitude10^15 case and bounded child runtime | A useful scalability trap, not a proof of every complexity claim. |

The frozen generator sorts **each pair's endpoints**. `(-24,-27)` in a failure
is a bad **generated result**, not malformed test input. The strongest new
counterexamples below avoid singleton/endpoint conventions entirely.

Other limitations are kept separate: the checker strips Markdown despite the
code-only prompt; its imports are restricted to typing, plus the existing `any()`
builtin compatibility. Neither import restrictions nor Markdown caused the three
selected subtraction failures. The subtraction normalization assertion does not
fully enforce every Python container/type convention. None of those gaps can
turn empty output for an internal cut/no cuts into correct code.

### Minimal CPU reproductions from preserved answers

These are new mathematical probes, not copied randomized-oracle cases. Every
input pair has`start <= end`.

| Saved answer | Base / cuts | Expected | Actual | Verified defect |
| --- | --- | --- | --- | --- |
|140.70TPS reduced head/GPU sampler; identical CPU-sampler code|`[(0,4)] / []`|`[(0,4)]`|`[]`| Result starts empty and is filled only inside the cut loop. |
| Same two answers |`[(0,4)] / [(-1,5)]`|`[]`|`[(0,-1)]`| Left fragment is admitted using cut-start versus base-end, rather than checking that it lies inside the base. |
| Same two answers |`[(0,6)] / [(1,2),(4,5)]`|`[(0,1),(2,4),(5,6)]`|`[(0,6)]`| Each cut is subtracted from the original interval and the results unioned; later results restore cells removed by earlier cuts. |
|121.75TPS full draft head/GPU sampler|`[(0,4)] / [(1,2)]`|`[(0,1),(2,4)]`|`[]`| Containment condition is reversed: a cut **inside** the base is treated as covering the whole base. |
| Same full-head answer |`[(2,2)] / []`|`[]`|`[(2,2)]`| Empty half-open base interval is returned as a nonempty piece. |

Across12 probes, reduced-head GPU and CPU answers each pass7/fail5; the full-head
answer passes9/fails3. These are diagnostics on already-written programs, not
model-capability scores. Original frozen failures also reproduce for all three
answers, including their final assertion text, not just a nonzero exit.

A separately **handwritten** positive control passes all12 probes and the unchanged
600-case oracle plus10^15 endpoint check. It proves the contract/checker are
jointly satisfiable and the reproducer works. It does **not** repair the model,
qualify speed or convert any failed answer to a pass.

The reduced-head CPU/GPU final replies retain SHA-256
`9290889584272067818040bbf5e3f29deb449bff3f95d2fc7058d19ba1d1e1f8`;
their reasoning hashes are also identical. All12 protected source/request/answer/
arm files were hashed before/after; none changed. No reasoning text is published.

### What would fix the generated algorithm, versus generation quality

A correct subtraction implementation keeps the **current surviving fragments**
as its loop invariant, returns the base union when cuts are empty, clips overlap
fragments to the base, splits an internal cut into two survivors, and drops empty
half-open pieces. This is a verified software remedy for these emitted functions.

The appropriate agent workflow is actual execution of visible project tests,
inspection of failures and edits followed by independent held-out tests. Generic
boundary-test instructions can be evaluated in a **separate** agentic workflow;
do not insert these answer-derived probes or oracle contents into the frozen
first-answer prompt. Keep repair latency, tool execution and first-answer results
separate. The earlier real tool-workflow passes did not settle strict final replies.

## 2. Publisher guidance: no demonstrated sampling/template fix

Primary [model card](https://huggingface.co/ornith-ai/Ornith-1.5-9B/blob/489cb97981b8654bcfcf30ce1f94ed1b62e07b53/README.md),
pinned repository revision`489cb97981b8654bcfcf30ce1f94ed1b62e07b53`:

- Precise coding: temperature0.6, top-p0.95, top-k20, min-p0,
  presence-penalty0, repetition-penalty1. These **already match** the saved requests.
  General-task temperature1/presence1.5 is not a coding fix to apply blindly.
- Thinking is expected, with a separate reasoning field and real parsed tool calls.
  Public benchmark scores use different harnesses, multiple runs and often much
  larger token allowances. They do not guarantee this fixed8192-cap task passes.
- The [publisher template](https://huggingface.co/ornith-ai/Ornith-1.5-9B/blob/489cb97981b8654bcfcf30ce1f94ed1b62e07b53/chat_template.jinja)
  is intentionally modified from Qwen. Preserve the reviewed embedded template
  SHA-256`f55f52930aa8bf44ab5cb85f99370fcc3c56e9a85640b812086d5330bce5d86b` and
  developer-role compatibility. Existing CPU render receipts show equality for
  ordinary user/system/tool turns; the publisher rejects developer roles.
  Those receipts predate full acquisition and say so; later full-artifact receipts,
  not those early flags, establish weight integrity. No need to rerun old fixtures.
- The card warns static YaRN can hurt ordinary-length quality. No context-extension
  or RoPE override is justified for this182-token input/131072 configured capacity.

Native rendered token IDs/parser boundaries still need comparison in a future
diagnostic. Different template hashes alone are not evidence of a bug.

## 3. Speculative-decoding research: credible risk, unproven local cause

Primary [issue25618](https://github.com/ggml-org/llama.cpp/issues/25618) remains open
as reviewed2026-11-10. Its reports include Vulkan Ornith9B, Q8 targets, CPU/Metal/
CUDA variants, and operator-level single-row versus batched differences. Useful
specific evidence:

- [Vulkan operator isolation, Aug24](https://github.com/ggml-org/llama.cpp/issues/25618#issuecomment-5392171333):
  captured Q8×F32 matmul switched to staged Q8_1 activations for multi-row verify;
  another independent difference was fused versus ordinary ADD/RMS reduction.
  Earlier recurrent/rollback differences were corrected as downstream observations,
  not the first cause. Removing one boundary did not fix the complete model.
- [Ornith9B Vulkan report, Oct18](https://github.com/ggml-org/llama.cpp/issues/25618#issuecomment-6253979017):
  Q4 target, older b10582, Strix Halo. Relevant architecture/backend family, but not
  this Windows RX7900XT/Q8 binary. Its worse code results are a small external sample.
- [CUDA diagnostic, Oct27](https://github.com/ggml-org/llama.cpp/issues/25618#issuecomment-6441719728):
  operand precision and reduction order both matter; fixing only one still diverged.
- [CUDA small-batch patch report, Nov3](https://github.com/ggml-org/llama.cpp/issues/25618#issuecomment-6603709784):
  better parity in its reported set, but limited coverage and about12% long-context
  speculative slowdown. Not a Vulkan fix or a quality-free speed promise.

**Scope correction:** the CPU-sampler arm changed token selection, not target
matrix/attention/state computation. Its identical output excludes target GPU
sampling as the sole cause; it does not test CPU model arithmetic. The full-head
arm excludes vocabulary pruning as the sole cause, not target batch variance.

Our target samples at temperature0.6. Different trajectories under stochastic
decoding are not by themselves evidence of incorrect verification or degraded
quality. Same seed does not ensure different algorithms consume RNG identically.
Exact target logits on a fixed token prefix, rejection/state checks, and independent
task correctness are more informative than final-text equality alone.

### Remedies not to misapply

| Primary source | Observed status/pin | Applicability |
| --- | --- | --- |
| [PR31031 reduced draft head](https://github.com/ggml-org/llama.cpp/pull/31031) | Open, head`632d8e3106d867de7775a59322c19312b4ff476d` | Already incorporated; full target must remain intact. Claims about unchanged target distribution assume correct target/state/sampler behavior; throughput tables are not accuracy acceptance. |
| [PR25919 reasoning-budget/GPU sampler](https://github.com/ggml-org/llama.cpp/pull/25919) | Open, head`067b416473039ec76e7196ee19727b5ac1b85b21` | Already incorporated. Author's logprob follow-up explicitly tested MTP off; it does not close combined MTP/forced-token GPU acceptance. No reason to reapply it. |
| [PR26358 FA packing gate](https://github.com/ggml-org/llama.cpp/pull/26358) | **Closed, not merged**, head`20a1114e5e465d18c99e62e1ce9b01aefaf0cdd3` | Author later expressed uncertainty and stopped work. Comments acknowledge early tests did not reproduce the bug. Do not treat this as an approved universal Vulkan fix. |
| [PR31504 CPU batch-invariant matmul](https://github.com/ggml-org/llama.cpp/pull/31504) | Open, head`42177717f7fba452d1d88802a95358ed5d9a4feb` | x86/Q4 changes, with a remaining divergence disclosed. Not an RX7900XT/Vulkan/Q8 repair; CPU layer tuning is outside scope. |
| [Issue28111](https://github.com/ggml-org/llama.cpp/issues/28111) | Open **issue**, CUDA SM120/IQ quants | Its four-/five-column boundaries are not Vulkan dispatch thresholds. Local`mul_mat_vec_max_cols` is8; MTP3→4 is not automatically a matrix/vector crossover. |
| [vLLM batch-invariance docs](https://docs.vllm.ai/en/stable/features/batch_invariance/) | Beta; deterministic kernels can cost performance | Describes the right invariant, not a llama.cpp setting. Listed AMD support is Instinct gfx90a/gfx942/gfx950, not this RDNA3 card. No vLLM migration/download is implied. |

Local FA still has a broad small-N packing predicate, **but** its shader carries
`gqa_iq1` token indexing. The old predicate alone cannot prove the historical bug
exists in this version. Verify actual token/mask addressing with captured operands
before adopting an old gate. The trace's small FA time share does not make FA
irrelevant to correctness: one wrong low-cost operation can affect every next token.

## 4. What higher-precision controls really establish

Inspected local source is the pinned base
`6c01da6278ab6c69ed67d9124806b50d2b299ba7`, plus preserved draft/budget patches.
No engine source was edited. Source files/hashes are recorded privately with this
audit. Public base references:

- [ggml.h](https://github.com/ggml-org/llama.cpp/blob/6c01da6278ab6c69ed67d9124806b50d2b299ba7/ggml/include/ggml.h):1450–1483.
- [Vulkan selection](https://github.com/ggml-org/llama.cpp/blob/6c01da6278ab6c69ed67d9124806b50d2b299ba7/ggml/src/ggml-vulkan/ggml-vulkan.cpp):6092–6134,6438–6448,6500–6507,6850–6872.
- [Model precision policy](https://github.com/ggml-org/llama.cpp/blob/6c01da6278ab6c69ed67d9124806b50d2b299ba7/src/llama-model.cpp):1377–1423.

`ggml_prec_set_src(op,F32,1)` describes minimum operand conversion precision;
`ggml_prec_set_acc(op,F32)` is a **separate** accumulator constraint. Setting one
does not set the other. Neither fixes reduction order, normalization fusion,
attention addressing or recurrent rollback by definition.

The Vulkan source gate rejects Q8 activation conversion for explicit F32/F16/BF16
source precision. Its matvec route then has a non-Q8 F32 activation path. However,
the broader GEMM selector receives **accumulator precision**, not the exact src1
hint, and can prefer an available F16 operand pipeline on cooperative-matrix
hardware even after Q8 conversion was disabled. Therefore **a graph F32 source
annotation alone is not sufficient evidence of end-to-end F32 operands**.
Require observed selected operand/pipeline types, or an explicit selector fix
that enforces the requested minimum and fails rather than silently narrowing.

The current model metadata loader populates an activation-Q8 policy for protected
weights; it is not a user-facing F32 override. `build_lora_mm` already applies that
policy and the reduced-head patch carries it to copied rows. Do not add a second
inference engine or silently modify the GGUF to introduce precision experiments.

Recommended **conditional** remedy: if replay isolates a Q8-activation path switch,
keep that operation's stored Q8 weights and Q8 caches, route single-/multi-row
calls through the same validated floating-activation/accumulation policy, then
test normalization and state boundaries too. Log actual pipeline/type/reduction
choices. Possible costs include extra operand traffic, slower scalar kernels,
larger staging/workspace and lower acceptance/speed. No120TPS estimate is justified.

## 5. Quality-first validation matrix — proposed, NOT executed

All future model/GPU actions require separate explicit authority. Keep the exact
Q8_0 artifact, target/draft Q8 caches, context131072, thinking,8192 cap, owner
workloads, baseline sampling and normal benchmark guards. The newly configurable
interactive limits must **not** be used to relax benchmark resource gates.

| Stage | Change / evidence | Decision rule |
| --- | --- | --- |
| A · completed CPU audit | Execute preserved functions in isolated5s children; replay frozen oracle and new valid-input probes; handwritten positive control | All three original assertion failures reproduced; all protected files unchanged; control passes. Does not qualify a model. |
| B · CPU/source checks | Verify actual rendered prompt/token/parser contract from existing artifacts; test forced budget-token/clone/reset logic across accepted/rejected/all-accepted/EOG cases; audit target/draft head routing and stored Q8 row maps | Any mismatch blocks a GPU proposal. Existing F32-only synthetic tests are not real Q8/Vulkan fidelity. No blanket template replacement. |
| C · bounded operator/state diagnostic | Predeclare a changed diagnostic, not a replay of the stopped reference. Same token prefix/pre-state, single-row vs verify-width rows; compare Q8 matmul, normalization, FA Q/K/V/mask, recurrent state before/after reject | Find first difference; record full-row hashes, ULP/absolute error and target top-two margins. Replay identical captured operands. Operator/capture instrumentation must reproduce reference hashes before its conclusions are trusted. |
| D · precision/path candidate, only if C identifies a boundary | Narrow GPU selector/precision/reduction fix on the same model; prove observed operand and accumulator types, single-/multi-row consistency, target full vocabulary and exact copied-row fidelity | A small cosine/NMSE error or correct immediate argmax alone does not prove invariance. Require fixed-prefix full logits/state parity for the diagnostic claim; disclose remaining mismatches. No broad quality claim from per-op tests. |
| E · budget isolation | Compare fixed-prefix behavior before and at forced reasoning end; instrument forced-token ordinal, budget counter and accepted/rejected state updates without publishing reasoning text | Correct state/forced tokens on the combined MTP/GPU path. CPU budget helper tests alone do not close it. Do not shorten thinking or enlarge8192 to hide failure. |
| F · real model/task quality | Complete unchanged oracle answers plus preregistered independent code/graph/cache tasks, actual read/edit/test/recovery tool execution and exact final replies; include fresh and reused-session histories | All scheduled original correctness/format/lifecycle gates pass. Report first answer and test-feedback repair separately; include all failures. A finite test set supports only scoped nonregression, not universal quality equivalence. |
| G · matched performance | Existing fresh matched order and correctness/resource/retirement gates, same requests/seed42 and all scheduled positions; broader stochastic seeds only if separately predeclared | Retain the declared native-rate metric, reasoning/final counts and total task time separately. No failed/truncated partial rate, handwritten code or best-seed selection is eligible. No automatic rollout. |

A non-speculative reference would help, but the prior one stopped after2159 tokens
on shared-GPU growth. Its correctness is **unknown**, not a failed no-MTP answer
and not a reference to replay unchanged. A new diagnostic must address a distinct
question with a bounded predeclared scope and unchanged guards. If resource guards
prevent the required evidence, stop with that unknown rather than claiming a cause.

An optional greedy/token-parity diagnostic would change the sampler solely to
localize numerical/state differences, **not** replace the production0.6 contract
or count toward quality/speed acceptance; it also needs authorization. Under the
real stochastic sampler, judge distribution/state correctness and independent
task outcomes, not a demand for cross-algorithm byte-identical final answers.

## 6. Evidence and limits

Reproducer:`scripts/checks/audit_ornith_interval_failures.py`; five focused tests:
`scripts/checks/test_ornith_interval_audit.py`. The audit imports no runtime,
performs no HTTP/network operations, and executes generated code only in restricted
isolated child processes with timeouts. This is verifier-style restricted
execution of the already-reviewed saved code, not a claim of a general-purpose
adversarial sandbox. Original answers/requests/arm receipts are never rewritten.

Final observed verification: **5/5 focused tests passed**; repository checks passed
106 Python syntax files,20 skills and22 PowerShell files with no failures. All
three original assertion texts matched; all12 protected input hashes remained
unchanged. Model loads and new inference requests were both zero.

Private durable receipts:
`D:\Codex\strata\model-setup\2026-11-10-ornith-correctness-audit-v1`.
The final request-verified audit also checks sampling/budget fields, original
assertion text, cleaned-code identity, CPU/GPU hashes and all12 input hashes.
Handwritten control scratch is removed only after its children exit; reports and
source recipes remain. No raw generated answers or reasoning are added to Git.

The prior168 passing CPU checks established harness behavior, not model coding
accuracy. The later interactive-RAM repair and pending UI build do not explain
these mathematical defects or block read-only research. The independently correct
unpaired frontier remains85.4554TPS; the23 speed-pilot failures and all original
retirement witnesses remain unchanged. No upgrade, replacement acceptance or
other9B retirement is implied by this research.

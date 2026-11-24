# 2026-11-01 — Qwen3.6 HauhauCS Q4_K_M guarded Vulkan screening

Status: exploratory, **not an accepted upgrade**. The generation target is
75–80 tok/s at configured context131072, retaining the exact Q4_K_M model and
quality. Short structured replies reach that rate; the best three-pass short
coding screen pools71.42t/s, and one near128K structured reply measures66.58t/s.
The target is not qualified. No installed route, default, 9B profile or Strata profile changed.
Strata remains stopped. A new-model download has not been started.

## Scope and reproduction

Windows llama.cpp b11988, commit `abb76ab38`, native Vulkan0 RX7900XT20GiB,
Ryzen5900X12C/24T, 32GiB host RAM. The executable SHA256 is
`da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036`.

Target: existing
`F:\models\HauhauCS\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf`,
21,166,758,016bytes. The CPU projector remains configured. The target contains no
NextN head. Actual MTP uses the previously verified official Q8_0 donor at
`F:\models\ggml-org\Qwen3.6-35B-A3B-GGUF\mtp-Qwen3.6-35B-A3B-Q8_0.gguf`,
SHA256 `f6cb995fab78e7284097b2e13508e8daad4ffc6a747b433aef399f4e48524b5a`.
Its tokenizer equality and head tensors were established before these runs;
draft/accepted-token counters now establish actual MTP execution.

One generated-work root: `D:\Codex\strata`, NTFS BC35429A. Reuse the existing
task directory:
`benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen`.
Owner: this optimization task. New output is bounded logs, plans, answers and
measurements, not weight copies or compiler outputs. TEMP/TMP/TMPDIR stay under
`D:\Codex\strata\state\tmp`; Python runs with `-B` and bytecode disabled.
Every attempt has a Toronto date/name and its exact executable/argv in plan.json.

Runner: `scripts/benchmarks/qwen36_performance_screen.py`. It reuses
`scripts/runtime/qwen36_allocation_guard.py`, a private Windows ownership mutex
and Job, one loopback endpoint19083 and suspended attach-before-resume. Shared
ports8082/19082 remain absent. No process-name termination or unrelated-service
changes occur. Every completed/stopped attempt so far confirms owned retirement.

All runs retain context131072, one slot, target Q8_0 K/V, batch512, flash attention
and original weights. Candidate microbatch and CPU placement changes are explicit.
Admission requires8GiB available RAM/commit; early stop5GiB protects the4GiB hard
floors. The1s telemetry watchdog, dedicated-GPU headroom, shared-memory growth,
paging and new native/System/WHEA/display-error stops remain enabled.

## Measured performance

These are native **generated** rates, separate from prefill. JSON requests have
46 actual prompt tokens and138 generated tokens unless occupancy is stated.
Greedy sampling and disabled thinking are benchmark modes; they have not replaced
the user's provider sampling/thinking configuration. Every ordered position is
retained, including cold positions. No peak-only upgrade is accepted.

| Candidate | Ordered generated tok/s | Observation |
| --- | --- | --- |
| CPU experts16, MTP off, threads12, ubatch256, no repack | 40.59 /40.10 /40.29 | First clean three-repeat screen |
| CPU experts10, MTP off, otherwise same | 51.46 /50.71 /50.75 | More GPU-resident experts |
| Above with CPU repacking | 49.87 /49.70 /48.70 | Prefill147–164t/s versus78–83; decode slightly lower |
| CPU experts14, MTP1, ubatch128, threads12 | 50.83 /50.62 /53.41 | All69 drafts accepted per reply |
| Same, MTP2 | 42.79 /61.71 /63.77 | Large cold/warm spread; do not omit first position |
| CPU experts12, MTP2, threads12 | 67.02 /67.33 /67.21 | Stable short screen |
| Above, threads6 | 68.50 /69.27 /71.84 | Modest improvement; further matched qualification needed |
| Above with repacking | 68.74 /69.54 /68.57 | Lower prefill latency, similar decode |
| Same, MTP3 | 78.54 /78.45 /79.66 | All outputs identical;102/105 drafts accepted |
| Above, one physical core per CCD0 core | 79.31 /80.12 /80.57 | Small change, not independently accepted |
| Above, draft worker count1 | 78.67 /79.45 /81.54 | Within screening variability |
| CPU experts16, MTP3, GPU expert cache1024MiB, no repack | 38.38 /39.94 /41.14 | Does not improve the selected performance frontier |
| CPU experts12, MTP3, repack, threads6, **8,206 prompt tokens** | 81.57 /82.80 /82.54 | Cold prefill397–400t/s, TTFT20.53–20.70s; zero reused prompt tokens |

The8K screen retained at least12.51GiB available RAM; peak dedicated GPU18.86GiB,
peak shared228.46MiB. Shared totals include pre-existing usage and host buffers;
they are not an independently measured spill diagnosis. Configured131072 capacity
is not evidence of128K occupied-input performance.

## Allocation and guard findings

`--no-repack` alone with automatic mmap/prefetch stopped at4.31GiB available RAM.
No generation occurred. `--load-mode none` avoided that eager-loading peak, but
ordinary layer offload without `--no-host` crossed the shared-memory guard.
Non-mmap loading plus `--no-host` subsequently reached readiness and generation.
These observations do not establish the cause of the earlier WHEA crash.

MTP with ubatch256 stopped on sustained shared-memory growth. Reducing ubatch to128
allowed MTP execution without changing target cache precision or the guard.
The native log for a representative CPU12/repack/MTP3/ubatch128 run reports:

| Allocation | Native MiB |
| --- | --- |
| Target CPU / CPU_REPACK model | 1742.81 /4176.00 |
| Target Vulkan0 model | 14256.90 |
| Target Vulkan0 KV / recurrent state | 1360.00 /251.25 |
| Target Vulkan0 / Vulkan_Host compute | 260.00 /38.40 |
| External head CPU / Vulkan0 model | 515.31 /1372.68 |
| External head Vulkan0 KV, f16 | 256.00 |
| External head Vulkan0 / Vulkan_Host compute | 42.50 /34.00 |
| Projector CPU compute | 248.10 |

Each context also reports0.95MiB Vulkan_Host output. These are logged buffers,
not a summed physical-residency estimate. Unreported upload/staging allocation
stays unknown. Actual resolved load mode is `none` in verbosity4 logs.

An event reader's sparse reverse XPath query returned WinError1460 during first
compute. The repaired reader takes a bounded unfiltered tail, verifies cursor
coverage and fails closed on overflow/reset. Three focused no-load regressions
and a native probe passed; the1s watchdog was preserved. No broad test reruns.
A separate read found no new System/WHEA/display errors after guarded execution
began at21:30:20Z. The earlier15:51 local WHEA record predates these guarded runs;
its initiating cause remains unresolved.

## Coding and quality findings

The original interval task and original verifier remain unchanged. A separate
v2 verifier permits harmless `isinstance` and typing annotations while retaining
all600 randomized oracle cases and the large-endpoint assertion. Earlier scope
errors remain recorded; CPU-only rechecks are separate receipts, not rewritten
benchmark successes.

The original prompt leaves the shape of `base` insufficiently explicit for this
model. A **distinct** `code-explicit` workload adds that base and cuts are both
lists of interval pairs; it does not replace historical prompts/results.

With that explicit contract, MTP-off passed all three replies at
48.47 /48.41 /48.36t/s. MTP3 produced a correct first reply and an incorrect
second reply in repeated runs, around69–72t/s. Raising draft p-min to0.5 and
probabilistic draft sampling did not remove the observed second-reply failure.
MTP4 also produced an incorrect first reply. Failing screens stop their remaining
positions; no pooled correct-code result is available for them.

The author's recommended coding/thinking mode was also screened. A4096-token cap
truncated one response; an8192 cap allowed natural completion at6690 tokens and
69.15 generated t/s, including reasoning, but the code still used the wrong input
shape. This is not a correct-code throughput result.

The first/second-reply pattern warrants investigation of native MTP state. It is
consistent with, but does not prove, the older upstream
[state-retention report](https://github.com/ggml-org/llama.cpp/issues/26425), closed
as stale/not planned rather than a verified fix. Pinned source retains a
`pending_h` embedding across process() calls and uses it for a new prefill's first
token; begin() resets the sampler but not that carryover. This is a concrete code
path to investigate, not a proven attribution of every incorrect answer.

Cache isolation then produced a reproducible mitigation in this screen:

| Server cache setting, all other code-explicit/MTP3 settings matched | Ordered generated tok/s | Oracle |
| --- | --- | --- |
| RAM prompt cache0, checkpoints32 | 71.56 /69.99 | First passes, second fails |
| RAM prompt cache0, checkpoints0 | 71.61 /68.94 /71.02 | 3/3 pass |
| RAM prompt cache8192MiB, checkpoints0 | 71.70 /68.92 /70.82 | 3/3 pass |

Only disabling checkpoints was needed in these cases. Keeping the RAM prompt
cache retains the opportunity to reuse saved whole prompts. This does not prove
all warm-prefix paths are correct or fast: Qwen recurrent-state rewinds without
checkpoints may require full prefill. Checkpoint placement also changes prefill
batch boundaries, so the observations do not isolate stale state from numerical
differences in batched kernels. Do not claim an upstream bug fixed or a universal
quality guarantee. Target Q8 KV and131072 context remain unchanged.

Further screens narrow these findings:

- Checkpoints0 with threads8 passed3/3 short coding replies at
  72.03 /70.52 /71.86t/s. The gain over threads6 is small and not independently
  accepted. MTP4 still failed its first coding reply at74.07t/s even with
  checkpoints disabled, so increasing draft depth is not a qualified upgrade.
- Moving a thirteenth expert layer onto the GPU (CPU11, ubatch64, Q8 draft KV)
  hit the dedicated-headroom guard before readiness. Native target compute was
  441MiB, versus260MiB for the selected ubatch128/CPU12 case: smaller ubatch did
  not imply smaller workspace. No guard was relaxed and no generation occurred.
  The earlier recorder omitted the worker's aborting sample, so its recorded GPU
  maximum is only a lower bound and the exact abort value is unknown. The recorder
  now retains that sample; one focused no-load regression verifies it.
- At8,222 actual input tokens, both F16 and Q8 draft KV emitted the same639-token
  code and failed the same normalization case63. Rates were73.63 and75.83t/s,
  respectively. MTP-off also failed that same case at54.06t/s. All three recalled
  the ordered context keys. Therefore this longer-input failure is not isolated
  to MTP or draft-KV precision. No usable correct-code rate is accepted.
- The recommended coding/thinking sampler with probabilistic MTP, checkpoints0
  and explicit argument shapes naturally completed7035 tokens at71.01t/s,
  including reasoning, but failed a subtraction case. Thinking was not silently
  disabled to call this a quality pass.
- A single32,782-token JSON speed screen completed correctly at79.96 generated
  t/s,387.18 prefill t/s,84.72s TTFT and86.44s total. Peak dedicated18.84GiB,
  minimum available RAM12.07GiB. This is a one-repeat structured-output screen,
  not stable coding or near128K acceptance.

## Occupied128K and final placement screens

The CPU12 candidate crossed the unchanged1GiB dedicated-GPU headroom stop during
prefill, at77,312 processed tokens. The retained aborting sample measures
18.984558GiB dedicated usage,196,608bytes beyond that threshold. No generation
occurred. This is not a throughput result or permission to reduce the reserve.

Moving one further expert layer to RAM (CPU13) completed an actual128,014-token
input with the same131072 capacity, Q4_K_M body, Q8 target/draft KV and MTP3:

| Measure | Result |
| --- | --- |
| Generated tokens / rate | 138 /66.5837t/s |
| Prefill | 281.984t/s |
| First token / request wall time | 454.11s /456.157s |
| Fresh readiness | 19.188s |
| Accepted draft / proposed tokens | 102 /105 |
| Lowest available RAM / peak dedicated GPU | 11.632GiB /18.789GiB |
| Output check / owned retirement | JSON correct / verified |

This is one exploratory structured reply with zero prompt reuse, not a stable
long-code qualification. It is below75–80t/s and would require approximately
12.6–20.1% more decode throughput to reach that range. The better short/32K
figures cannot be substituted for this occupied-context result.

Two further placement alternatives were measured rather than assumed faster:

| Change | Ordered generated t/s | Result |
| --- | --- | --- |
| CPU24, native4096MiB GPU expert cache, no repack | 45.02 /46.77 /49.47 | Third code reply fails subtraction; min RAM6.886GiB, peak dedicated17.550GiB |
| CPU11, external MTP output matrix on CPU, repack | 43.50 | First code reply fails normalization; min RAM11.683GiB, peak dedicated18.826GiB |

The expert-cache log confirms4093.43MiB allocated for11094MiB of host experts;
it is not an expert-dropping approximation. The draft-output override confirms
head CPU1030.62MiB /GPU857.37MiB, versus515.31 /1372.68MiB before the override.
It frees515.31MiB of head VRAM but makes decoding much slower. Neither candidate
is promoted. Guards remained enabled and owned processes retired in both cases.

The best three-pass short coding screen uses CPU12, MTP3, threads8, ubatch128,
CPU repacking, F16 draft KV and checkpoints0. Ordered rates are
72.03 /70.52 /71.86t/s, pooled71.4194t/s. This is a screening result on one
explicit-contract task, not two interleaved acceptance pairs, proof of general
quality, or successful128K coding. The Q8 draft-KV screens and thinking results
remain separate measurements; reasoning tokens are never called correct-code TPS.

The [sanitized complete index](2026-11-01_qwen36-hauhaucs-q4km-vulkan-screen.summary.json)
lists45 guarded attempts and77 measured replies, including aborts and incorrect
outputs. All45 recorded owned processes retired. Original scope-limited verifier
failures and separately recorded rechecks are retained. Some early screens lack
the later source/invocation fields, and these screens do not satisfy every native
request-ID/integration gate in the full acceptance protocol. No upgrade is accepted.

## Research and tradeoffs

Keep target KV at Q8_0 or better. Cache quantization has model- and depth-specific
quality effects; low-bit custom forks are not a qualified substitute. See the
[upstream KV discussion](https://github.com/ggml-org/llama.cpp/discussions/23470).
The target's1.33GiB logged KV is smaller than its weight allocations; reducing KV
precision is not the primary optimization pursued here.

The [HauhauCS card](https://huggingface.co/HauhauCS/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive)
recommends thinking/coding temperature0.6, top_p0.95, top_k20 and no presence
penalty. Those settings are tested separately, not silently changed to inflate TPS.

[Unsloth's original Qwen3.6 MTP quant](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-MTP-GGUF)
offers `Qwen3.6-35B-A3B-UD-Q4_K_M.gguf`,22,663,387,424bytes at revision
`5bc3e238d916f48a861bac2f8a1990a0e9b7e98d`. This is different weights from the
current fine-tune and is not downloaded. An integrated head can avoid some
external-model duplication; its actual memory and speed would need measurement.

A bounded16MiB range read now verifies this exact Unsloth artifact's actual head:
GGUFv3,753 tensors,41 blocks, `nextn_predict_layers=1`, and20 block40 tensors with
the NextN projections/norms. Main-body tensors are F32/Q4_K/Q5_K/Q6_K/Q8_0;
the head uses F32/BF16/Q4_K/Q5_K/Q8_0, with no Q2/Q3 tensors in either group.
Type mappings were checked against pinned `ggml.h`/`llama.h`, not inferred from
the filename. Expected artifact SHA256 is
`0b21525e972670ed59e1812e170b27c26355381f0656ecc4e25617ece7dac58b`.
This is remote LFS metadata, not a locally verified full-file hash.

[Empero's Qwen3.8-35B-A3B-Distill](https://huggingface.co/empero-ai/Qwen3.8-35B-A3B-Distill)
is a community Qwen3.6-architecture distill, not an official new Qwen35B release.
At revision `bcc2dbe2f21b213625df2dc1a5a690212373af07`, its safetensors index
contains19 actual `mtp.*` tensors. Its published MMLU/ARC evaluations do not
establish superior coding quality or RX7900XT throughput. No replacement acquired.

[Cyber-Tiel Coder MTP](https://huggingface.co/peculiar-ragdoll/Cyber-Tiel-Coder-35B-A3B-GGUF-MTP)
is a newer coding-focused candidate with author-reported gains, an integrated
grafted Q3_K head and Q4_K_M artifact22,523,953,472bytes at revision
`b62212407346cb7aafcc8d2788a1844555002fd3`. Its card explicitly reports a general
knowledge tradeoff. Its hardware figures are not this machine's measurements;
card claims and head metadata do not qualify the actual local artifact. The
standard Tiel MTP repository currently lists Q4_K_S and Q4_K_XL, but no Q4_K_M.
Neither has been downloaded or substituted. Different weights would not by
themselves establish a fix for a native runtime-state defect.

A bounded16MiB HTTP Range read of the pinned Cyber-Tiel Q4_K_M artifact now
confirms actual GGUFv3 metadata and tensors, without saving a model copy:
753 tensors, `qwen35moe`,41 blocks, native context262144 and
`nextn_predict_layers=1`. Block40 has the actual NextN projections/norms and MoE
tensors. Its three draft expert matrices are Q3_K; the remaining head weight
matrices are Q8_0/F32. Non-head tensor codes are F32, Q4_K, Q5_K, Q6_K and Q8_0;
there are no Q2/Q3 main-body tensors in this header. Expected full-artifact
SHA256 from the pinned LFS metadata is
`5962eb46804f4d6198aadc34bc7efe472a0399f0147cea74ed5a20c2180168fd`.
It is an **expected** download hash, not a hash of a locally acquired model.
The detailed header receipt stays private under the existing task root.

## Next model proposal and remaining acceptance

My next trial recommendation is the original Unsloth Qwen3.6 integrated-MTP
Q4_K_M above. This is a different model from the HauhauCS uncensored fine-tune;
its refusal behavior and task quality must be compared explicitly. It tests an
integrated head and original weights without the newer coding candidate's
declared general-knowledge specialization. It does not establish75–80t/s in
advance. Integration avoids a separate model/context weight-loading path, but
the changed tensor mix means its actual peak allocation must be measured.

Proposed acquisition identity: repository/revision/filename/hash above,
22,663,387,424bytes, permanent destination
`F:\models\unsloth\Qwen3.6-35B-A3B-MTP-GGUF\Qwen3.6-35B-A3B-UD-Q4_K_M.gguf`.
No destination or replacement model has been created. The user reserved
replacement acquisition for model selection, so this report makes that next
decision concrete. Cyber-Tiel remains an optional newer coding-specific trial,
with its knowledge tradeoff and Q3 draft-head precision disclosed; it is not a
quality-neutral replacement recommendation.

After model selection, admission must recheck current host/disk headroom, verify
the acquired hash once, and reconcile the guard with the exact integrated-head
artifact before any load. Retain131072, target Q8-or-better KV, all host/GPU
guards and one owned private backend. Use its own tokenizer/template/MTP, screen
actual generated throughput and correct outputs, then the existing matched
acceptance protocol before changing a shared default. No Strata/Flash3.8Next or
9B route change is part of this proposal.

The present current-model phase is screened, not accepted or declared exhaustive.
Remaining work is model selection and full quality/performance qualification;
the user's overall75–80t/s objective is not complete.

## Reproduction, final state and cleanup

Best short-code screen, through the ownership/telemetry wrapper:

```powershell
$py = 'D:\Codex\strata\candidate-0.1.52\control\python\python.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$env:TEMP = 'D:\Codex\strata\state\tmp'
$env:TMP = $env:TEMP
$env:TMPDIR = $env:TEMP
& $py -B scripts/benchmarks/qwen36_performance_screen.py --case cpu-moe12 --mtp 3 --repeats 3 --depth 0 --repack --ubatch 128 --threads 8 --task code-explicit --checkpoints 0
```

The near128K run is the same guarded runner with CPU13, `--repeats 1`,
`--depth 128000`, `--task json` and `--draft-kv q8_0`. These are explicit benchmark
commands, not instructions to replay without fresh admission. Each private
case's plan.json preserves its complete native executable/argv with one host and
port. No raw launch is recommended and no shared profile is activated.

At2026-11-01T23:32:27Z, independent OS/PDH/ADL reads found no model/controller
process or listener on8082/19082/19083: available RAM19.587GiB, commit
headroom49.686GiB, dedicated GPU1.455GiB, shared123.70MiB. Final System error
query from21:30:20.5439559Z through23:33:11Z returned no new level1/2 events.
This interval does not prove that the earlier WHEA initiating cause is fixed.
Catalog, original Qwen profile, Strata profile,9B profile and original stopped
report hashes are unchanged. Strata remains off; unrelated work was not stopped.

Generated work stayed in the declared D: root. The task directory retains about
10.65MB of minimal unique plans, native timing/allocation logs, raw outputs and
failure witnesses, plus small range-metadata and final-state receipts, for this
report and the next model comparison. No replacement weight file, build tree,
dependency tree or new TEMP entry was left. One focused no-load fixture was
removed: exact task-relative `guard-fixture-mwajryuy`,4302bytes, recorded in
`focused-memory-sample-check.json`; regeneration and inactivity were verified.
An earlier auto-cleaned mock fixture did not retain a path/byte receipt, so no
additional deletion/recovery amount is claimed. Older protected TEMP originals
and all pre-existing evidence remain untouched. No Linux cleanup or VHDX/disk
recovery is claimed.

Final storage read: C47.69GiB, D355.86GiB, F189.77GiB free; D remains NTFS
BC35429A. Reviewed durable changes are this report/summary, the scoped AGENTS and
status entries, the guarded runner/verifier and guard/regression source. Original
preparation/stopped reports remain preservation inputs. No Hey Dummy plugin file
was changed. `git diff --check` passes; broad tests/builds were not repeated.

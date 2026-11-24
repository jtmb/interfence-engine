# 2026-11-01 — Unsloth Qwen3.6 integrated-MTP Q4_K_M

This is exploratory screening, not an accepted performance upgrade. The required
75–80 generated tok/s at context131072 remains an acceptance target. A configured
131072-token cache does not mean the request occupied128K. All failures and cold
positions belong to the result; a failed scheduled answer makes the complete
correct-code aggregate unavailable.

## Artifact, hardware and preservation

The user selected the original Unsloth integrated-MTP Q4_K_M. The downloaded file is
`F:\models\unsloth\Qwen3.6-35B-A3B-MTP-GGUF\Qwen3.6-35B-A3B-UD-Q4_K_M.gguf`,
22,663,387,424bytes, fully verified SHA256
`0b21525e972670ed59e1812e170b27c26355381f0656ecc4e25617ece7dac58b`.
Pinned repository revision: `5bc3e238d916f48a861bac2f8a1990a0e9b7e98d`.
The GGUF has753 tensors,41 blocks and20 actual NextN tensors in block40. Native
draft/accepted-token counters confirm execution, rather than inferring MTP from
the filename. This entry is text-only and needs no second head or projector.
The CPU projector and external Q8 head of the existing HauhauCS model are preserved.
See the [publisher's model card](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-MTP-GGUF).

Inference is Windows-native llama.cpp b11988, commit`abb76ab38`, Vulkan0 RX7900XT,
20,464MiB dedicated capacity. CPU: Ryzen5900X12C/24T; RAM:32GiB, two16GiB modules
configured at3200MHz. Kali WSL is the OpenCode client, not the inference host.
The executable SHA256 is
`da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036`.
No engine, driver, clock, BIOS, security or pagefile change was made.

The existing uncensored model's original benchmark batch and baseline profile are
preserved. Its71.42t/s short-code result used CPU12/F16 draft KV; its66.58t/s
near128K structured result used CPU13/Q8 draft KV. These are different workloads
and placements, not two guarantees from one profile. The user-selected interactive
registration uses the capacity-safe CPU13/Q8 profile. See the
[original, unchanged HauhauCS report](2026-11-01_qwen36-hauhaucs-q4km-vulkan-screen.md).
Strata's model assets/profile and the9B profile/default are not optimization inputs.

## Reproduction and safety

Source: `scripts/benchmarks/qwen36_performance_screen.py`, using the existing
`scripts/runtime/qwen36_allocation_guard.py`. All private runs use loopback19083
and retire before the shared controller can start. Every attempt has a Toronto
date/name, exact executable/argv, content-addressed source snapshots, synthetic
answers, raw timings, telemetry, native logs and exact retirement evidence.
The [sanitized machine-readable summary](2026-11-01_qwen36-unsloth-integrated-mtp-q4km.summary.json)
lists every attempt, including failures, every ordered response, context counts,
source hashes, allocations, latency, memory and backend environment.

One output root remains `D:\Codex\strata`, NTFS serialBC35429A. The task directory
is `benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen`.
Permanent model assets are on F:. No duplicate weight cache, new mount, installer,
compiler output or dependency tree was needed. TEMP/TMP/TMPDIR stay in the existing
D: state directory; Python uses`-B` with bytecode disabled.

All runs retain Q4_K_M, context131072, one slot, flash attention, target Q8_0 K/V,
batch512 and all experts. Draft KV is Q8_0. CPU placement, threads, compute
microbatch and MTP window are explicitly recorded per case. Repacking changes
CPU storage/kernel layout; it does not requantize the model. RAM prompt snapshots
and recurrent rewind checkpoints are separate from the full-size main/draft KV.
Disabling them can increase prompt reprocessing; checkpoint0 is not a proven
universal native-state repair.

The guard retains8GiB physical/commit admission,5GiB early stop ahead of4GiB hard
floors,1GiB dedicated-GPU headroom, shared-GPU growth and sustained-paging stops,
new native/System/WHEA/display-error stops,1s telemetry watchdog and90s startup.
The suspended process must enter the private Windows Job before resume; exact PID,
creation time, executable, argv and Job membership are verified through retirement.
A resource stop is not a successful benchmark or permission to relax a floor.
Earlier fatal WHEA CPU Load Store Unit evidence remains unexplained by these runs.

## Workloads, quality and interpretation

Fast code uses the frozen standalone interval task, explicit list-of-intervals
contract and independent600-case/large-endpoint/non-mutation assertions. Near128K
code adds exact ordered retrieval of three context keys. Its frozen prompt SHA256
is`11bda0fcd51238dd2702d12e09892b84e23f79705825e8c9c8b9033128d5cce2`;
actual formatted input is127,993tokens. Oracles are not supplied to the model.
The verifier accepts harmless typing annotations but retains the original
correctness assertions. No failed answer is rewritten to pass.

Fast screens use the matched greedy/no-penalty mode, not an assertion that greedy
is the publisher's optimal general setting. The
[official Qwen card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) recommends a
thinking coding mode with temperature0.6/top_p0.95/top_k20. One separate thinking
reply produced6,144tokens and passed the code oracle at70.73engine tok/s; it took
87.38seconds and the next request hit the shared-GPU guard. Reasoning tokens are
not correct-code throughput, and that failed complete run has no eligible aggregate.

Native decode rate uses`(predicted_n-1)/predicted_ms*1000`; the first token is charged
to prefill by this build. Pooled rates use the same raw accounting across all
scheduled eligible positions. Prompt-processing tok/s, engine decode tok/s,
first-token latency and complete-task time are separate fields. Structured JSON
speed is not a coding result. This is narrow task evidence, not a universal
quality guarantee or a cure for hallucinations/tool failures.

## Initial measurements and optimization findings

| Candidate | Ordered generated tok/s | Actual evidence |
| --- | --- | --- |
| CPU13, MTP3, threads8, ubatch128, short JSON |58.77 /89.02 /91.12|3 correct structured replies; cold position retained |
| CPU12, same, short code |79.23 /78.87 /78.82|3 correct natural replies,184 input tokens each |
| CPU12, same, near128K code |No output|Dedicated-GPU headroom stop during prefill; retired |
| CPU13, same, near128K code |64.77 /63.21 /62.19|3 correct natural replies plus all three retrieval keys each;127,993 input tokens |
| CPU13, short code |65.96|First answer failed; no whole-run coding aggregate |
| CPU13, host operations kept on CPU |69.91 /67.07 /68.09|Third answer failed |
| CPU13, balanced eight physical-core affinity |66.07|First answer failed; no speed gain |
| CPU13, MTP4 |63.00 /64.19 /67.45|3 correct short replies; slower |
| CPU12 plus gate/up of layer12 on CPU |72.94 /68.20 /71.04|3 correct short replies |
| Gate/up layers0..20 CPU, all down projections GPU |66.96 /73.62 /74.82|3 correct short replies |
| Gate/up layers0..18 CPU, MTP3 |75.94, truncated|2,048-token limit reached; invalid as correct-code TPS |
| Gate/up layers0..20 CPU, MTP6 |52.57 /66.23 /71.83|3 correct short replies; slower and more recurrent memory |
| Gate/up layers0..19 CPU, default draft microbatch |72.19 /73.90|Second answer failed |
| Above, main ubatch256/draft32, RAM prompt snapshots0 |71.87 /72.57 /74.47|3 correct short replies |
| Above, threads12 |70.85 /65.67 /68.85|3 correct short replies; slower |
| Gate/up layers0..18 CPU, MTP2/threads6 |67.25 /69.91 /70.39|3 correct short replies; slower |
| CPU12, host operations CPU, draft32/snapshots0 |65.03|First answer failed |
| Gate/up layers0..19 CPU, MMVQ disabled |73.38 /70.23 /71.44|3 correct short replies; no improvement |
| Gate/up layers0..18 CPU, draft32/snapshots0 |Truncated|No eligible aggregate |
| CPU12, main ubatch64/draft32/snapshots0 |70.96 /68.57|Second answer failed |
| Twelve CPU layers with Q6 tail-layer swap |69.08 /67.00 /68.47|Third answer failed |
| Gate/up layers0..19 CPU, ubatch256/draft32/snapshots0, near128K |67.90|Correct code and all retrieval keys; one-repeat screen |
| Gate/up layers0..18 CPU, MTP2/threads8 |73.36 /71.38 /71.49|3 correct short replies |
| Gate/up layers0..18 CPU, MTP4/threads8 |74.05 /74.27 /73.66|3 correct short replies |
| Same MTP4 candidate, near128K |66.24|Correct code and all retrieval keys; slower than MTP3 |
| Gate/up layers0..19 CPU, CPU repacking disabled |74.10 /71.20|Second answer failed |

Changing placement affects CPU/GPU synchronization and floating-point execution;
different generated code is not evidence of lost/removed experts. Nevertheless,
the failed correctness/truncation positions disqualify those screens. Larger MTP
windows, more threads and the MMVQ override did not establish a speed upgrade.
The override was scoped to one child process, with no global environment/driver
change, and follows the installed build's
[Vulkan kernel selector](https://github.com/ggml-org/llama.cpp/blob/abb76ab38/ggml/src/ggml-vulkan/ggml-vulkan.cpp).

Per-layer GGUF inventory shows Q4 gate/up tensors144MiB each, Q5 down tensors176MiB,
and three later Q6 down tensors210MiB. Pure gate/up CPU placement makes greater use
of the installed Q4 repack kernels and reduces logged GPU compute workspace, but
adds CPU/GPU boundaries. The tail-swap hypothesis saved model VRAM but was slower
and failed correctness. These are measured layout/tradeoff observations, not proof
of a single cause for all performance or model errors.

Background dedicated-GPU use changed naturally between cases, roughly0.9–1.4GiB.
No unrelated workload was stopped to improve a result. Shared totals include
pre-existing use and host buffers; a growth stop does not independently establish
physical GPU spill. Logged buffers are not interchangeable with measured physical
residency. Unreported staging size remains unknown. Interleaved fresh control /
candidate acceptance is still required before calling any setting an upgrade.

## OpenCode registration and lifecycle

The existing uncensored alias is`llamacpp/qwen36-uncensored`, with`#fast` and
`#thinking` variants, through the existing authenticated controller8082 and its
single private backend19082. Model weights/head/projector are reused in place.
Only reviewed new catalog/model/plugin-mapping spans are appended; the registration
helper preserves comments, escapes, existing bytes and no-op configuration mtime.
The original Strata/9B/default/provider settings and credentials are retained.

The opt-in profile marker`qwen_guard=conservative-v1` uses the same conservative
allocation guard as the benchmarks. It records and fsyncs exact suspended admission
before resume, joins both controller and private Jobs and confirms retirement.
Verified normal unload retires its admission marker; a failed or interrupted load
leaves a review marker and cannot automatically replay. Native/custom tools and
Hey Dummy's guidance remain available; no remote-provider guidance change is made.

An explicit`--initial-model` can select an unloaded Qwen at controller startup
without starting Strata's helper or changing the catalog default. Existing default
behavior remains unchanged when that option is omitted. Supervisor logs append so
the earlier unique failure log survives. No service is restarted during a benchmark.

The dependency-free managed guard qualification passed six checks, including a
real nested Windows Job using only a benign suspended Python sleep; no synthetic
host exhaustion or model load occurred in those fixtures. Native OpenCode2.2.2
listed the new alias with goal and MCP startup disabled in the owned private
fixture. Actual model/tool/unload integration is recorded separately from catalog
visibility and from performance acceptance.

## Final Qwen3.6 checkpoint

The complete Unsloth record contains27 attempts and59 response records with new,
unique request IDs. All27 owned processes retired. Best three-pass short-code
pooled rate:78.973t/s; that CPU12 placement cannot be promoted because its near128K
attempt hit the dedicated-GPU guard. The complete three-repeat near128K CPU13
screen pooled63.353t/s. The later gate/up CPU20 candidate completed one near128K
reply at67.902t/s, TTFT340.031s, prefill376.530t/s, task time345.578s,378 output
tokens,312 drafts/273 accepted. No cached input tokens were used. Its matching
three-repeat short screen pooled72.904t/s. This is not interleaved acceptance.

The latter near128K case retained at least13.641GiB available RAM, with peak
dedicated GPU18.593GiB and shared217.777MiB. Its actual native allocation log is:

| Buffer | Native MiB |
| --- | --- |
| CPU / CPU_REPACK model |515.31 /5760.00|
| Vulkan model |15327.70|
| Main / head Vulkan KV |1360.00 /136.00|
| Vulkan recurrent state |251.25|
| Main Vulkan / Vulkan_Host compute |104.10 /76.53|
| Head Vulkan / Vulkan_Host compute |10.89 /8.77|

Resolved load mode is`none`. These logged buffers are not added together to claim
physical residency; unreported staging remains unknown. The selected model/head,
unchanged guarded policy and full executable/argv are recorded in
`D:\Codex\strata\profiles\qwen36-unsloth-guarded.json` and its referenced run.

The additional exploratory entry is`llamacpp/qwen36-unsloth`, with fast/thinking
variants. It selects the above CPU20/MTP3 profile, not the memory-unsafe79t/s
placement. The default stays unchanged. No75–80t/s upgrade is accepted.

Real native OpenCode sessions for both aliases executed a completed`read` tool
on fresh values absent from the prompt, then returned the right value. With the
real native goal/MCP plugins disabled and the private null-goal RPC installed,
both CLI runs exited0 and the native outcomes were`succeeded`. Each explicit
unload returned unloaded state, retired the exact guarded identity, removed its
admission marker and left no backend19082 listener. The first no-goal fixture
run failed because OpenCode2.2.2 unconditionally called the unavailable goal RPC;
that failure remains recorded. The fix affects only the disposable fixture and
never activates, pauses or resumes the user's real goals.

Both models added prose/Markdown despite the strict single-line instruction.
Those original formatting checks still fail; functional read/relay/unload evidence
does not turn them into instruction-following or benchmark passes. Native session
IDs and separate verdicts are retained in`native-qwen-functional-summary.json`.

The Codex Browser check reached the existing monitor URL, but its root page
returned backend-unavailable after llama.cpp was unloaded. The authenticated
controller API remains available; the unchanged monitor root proxies to the
private backend and therefore is not qualified as an unloaded llama.cpp dashboard.
No Strata helper was started to hide this limitation, and no Chrome/Brave browser
was used. The temporary Codex tab was closed and its control session reset.

Final System-log query found no new critical/error events from
2026-11-01T21:30:20.5439559Z through the native integration check. This does not
establish the cause of the earlier WHEA assertion or prove future crash safety.

### Cleanup and retained consumers

Five managed-guard no-load fixture directories were removed, totaling1,159bytes:
`managed-guard-fixture-x1841nlq`348B,`managed-guard-fixture-1h6bpvc6`645B,
`managed-guard-fixture-gsgkw2f7`40B,`managed-guard-fixture-7dxnyoan`0B,
`managed-guard-fixture-nqyoxjpg`126B, all directly under the declared task directory.
Their exact ownership, containment, inactivity and regeneration evidence is in
`managed-guard-no-load-qualification.json`. Earlier control-task cleanup receipts
are retained separately and are not claimed as new disk recovery here.

Automatic approval review rejected deletion of
`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\opencode-registration-smoke`
with only`blocked by policy` supplied as the reason. No deletion command executed;
its eight files total1,013bytes. The exact target is now protected against retry
through another tool/path. Its inventory and refusal are in
`native-fixture-cleanup.json`; source and native histories remain preserved.

The new F: model and installed guarded profiles are retained for the registered
provider entries until the user retires them. The installed engine/control Python
remain runtime dependencies of that service. Bounded unique benchmark replies,
timings, failed assertions, host samples, logs and deduplicated source snapshots
remain the performance/quality decision evidence. There are no new compiler or
dependency trees, duplicate model caches, or task-root files over10MiB. Protected
older paths were untouched. At that benchmark checkpoint no Linux/VHDX or
model-file space recovery was claimed. Subsequent user-authorized legacy Strata
Qwen3.6 retirement is recorded separately in operations/status.md and the exact
dated task-root removal receipts.

The user subsequently selected the linked Qwopus3.8-27B-Coder-Flash for the next
setup investigation. This Qwen3.6 checkpoint remains below target; its evidence,
working registrations, Q4_K_M/131072 settings and guards are preserved while that
separate model is verified.

The later managed OpenCode request tripped the dedicated-GPU-headroom early stop;
its admission remains `stopped_requires_review`, with verified process retirement.
This plugin fix does not clear the latch or qualify another load. The user then
directed Strata unloading and retirement of the old Strata Qwen3.6 Q4_K_XL only.
All engines/controller are stopped. The newer Q4_K_M models and their evidence
remain. Qwopus acquisition completed with the full pinned publisher hash verified;
no runtime registration, load or qualification has been performed for Qwopus.

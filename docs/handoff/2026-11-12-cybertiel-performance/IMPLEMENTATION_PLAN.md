# CyberTiel performance recovery: one-shot executor plan

Repository: **jtmb/veyra-monorepo**. Reviewed snapshot: **ab979bd622c4c92ba487936c6b815df90e988248**, dated 2026-11-12. This is a research deliverable; no repository code was edited, and no model, build, benchmark, or host probe was run.

**Recommended course:** preserve the working CPU17/cache-enabled installation; correct measurement and experiment-isolation defects; replay the unchanged engine under recorded host conditions; then evaluate independent, bounded candidates. The repository supports host state as the leading hypothesis, but does not prove a specific engine defect or justify an unconditional engine rewrite.

The numbered sections follow HANDOFF.md §15. Unless prefixed **tooling/**, shortened file paths below are relative to **libs/strata-workbench/**. Line anchors refer to the reviewed commit. All performance thresholds below are **proposed decision rules for the executor**, not additional measurements.

## 1. Diagnosis and confidence

### Established evidence and corrections to the handoff

| Observation | Repository evidence | Consequence |
|---|---|---|
| Accepted historical request: 8,538 prompt tokens, 5,215 generated tokens, 772.32 prefill tok/s, 73.77 decode tok/s, acceptance 0.72995. | [Historical timings: 7–9][E1]; [accepted result: 12848–12910][E2]. | A historical reference, not current performance. Its frozen request and sampling must be reproduced before attributing differences to execution conditions. |
| Current CPU16/cache-off: 8,070 newly processed tokens, 269.35 prefill and 23.76 decode tok/s. Long generation: 8,072 prompt tokens, 861 output tokens, 283.51 prefill and 24.54 decode tok/s. | [Cache-off log: 371–378][E3]; [long-decode log: 542–547][E4]. | The slow result survives removal of cache flags and longer generation. Cache flags or CPU17 are not necessary causes. |
| A slow current 8K request already has **0.73529 acceptance and 2.47 mean accepted length**, while decoding at 25.13 tok/s. | [Context-curve log: 415–422][E5]. | The handoff's 57–65% acceptance range is incomplete. Improving acceptance alone cannot explain recovery from this slow sample to the historical rate. |
| The context-curve “8K” and “12K” prefill rates process only **4,712 new tokens** after restoring 3,358 and 7,558 tokens respectively. | [Context-curve log: 388–464][E6]. | The reported 200.54/157.17 tok/s are suffix rates at those occupied contexts, not independent cold 8K/12K results. |
| UI cache suite passes 2/2, accuracy 1.0, with the same 15,198-token prompt: 76.578 s cold TTFT → 0.157 s warm TTFT. The older 8K 30.331 → 0.150 s observation is a one-output-token **request-wall** measurement. | [UI cache summary][E7]; [prompt-cache operation record: 17–37][E8]. | Preserve the 15K TTFT result and report 8K TTFT and wall time separately. Do not silently relabel the older 8K wall metric as an exact TTFT measurement. |
| The supplied measurements record identical model hashes and a matching runtime DLL receipt. Raw argv differs in model/projector paths **and port 19083 versus 19082**. | [Measurements][E9]; [accepted plan: 1–165][E10]; [current cache-off plan][E11]. | Normalize only verified asset paths and the owned transport port. Do not normalize sampling, placement, environment, cache, or engine differences away. This review did not independently hash live payloads. |

**Metric definition matters.** The runtime reports generation TPS using **max(predicted_n − 1, 0)**: the first generated token comes from the final prompt evaluation. Preserve the native predicted_per_second field; pooled native decode is the sum of those generation steps divided by summed predicted_ms/1000. Prefill uses newly processed prompt_n. The UI currently pools total output tokens over decode seconds, so its 23.48 tok/s aggregate from two 15-token answers is neither the same denominator nor a sustained-decode qualification. Preserve old results and add explicitly versioned metrics. [server-common.h:461–481][C1]; [server-common.cpp:141–158][C2]; [benchmark_service.py:47–61][C3]

### Ranked hypotheses

Confidence describes relative support from this repository, not a measured probability.

| Rank | Hypothesis | Confidence and supporting evidence | Evidence against / unresolved limit |
|---:|---|---|---|
| 1 | **Host memory, competing workloads, WSL residency, or scheduler state** | **Medium-high relative confidence; unproven cause.** Historical initial available RAM was 25,468,432,384 B; cache UI started at 20,209,405,952 B and failed speed UI at 14,142,156,800 B. Historical load readiness was 13.328 s; current runs take roughly 23–31 s. Commit capacity and initial GPU residency also differ. | No controlled WSL-stop/reboot replay exists. Paging counters are system-wide and do not identify WSL or pagefile traffic as the bottleneck. The cache pass and speed failure occurred in different host conditions. [Accepted result][E2]; [cache telemetry][E12]; [speed telemetry][E13]. |
| 2 | **Vulkan allocation, transfer, or scheduling behavior under pressure** | **Medium.** The speed suite aborts on shared growth. Historical ReBAR capability records list eligible memory types 2/6/10/14; current records list 2/6. Allocation chooses among compatible memory types and can fall back or stage transfers. | Both capability records pass the existing requirement. Different indices/output hashes do not prove a driver change, disabled ReBAR, a different actual allocation, or causation. GPU utilization/power cannot distinguish useful compute from waiting/transfer work. [Accepted plan][E10]; [current plan][E11]; [Vulkan allocation: 147–247][C4]. |
| 3 | **CPU expert locality or CPU/GPU scheduling** | **Medium.** Several GiB of CPU weights and pageable workspace make locality relevant. MTP multi-token verification selects batch threads, so “about 11 busy cores” does not identify the configured 16-thread pool. | CPU16 buffers match historical placement. The mapped-release loop requires MEM_MAPPED input, whereas ordinary none-load CPU weights use allocated buffers; lazy mapping is still possible, so the source type must be observed; no measured expert-copy traffic establishes a per-token reread problem. No-op-offload already disables the obvious opportunistic host-weight promotion. [workspace selection: 507–519][C5]; [thread selection: 2756–2777][C45]; [expert upload: 19–48][C6]; [scheduler: 1115–1127][C7]. |
| 4 | **Driver, OS, memory-budget, or power-state change** | **Low-medium.** Vulkan inventory and commit capacity observations differ; the historical driver/OS state is not adequately fingerprinted for equivalence. | CPU boost and high GPU power weaken a simple fixed power-cap story, but do not rule out all OS/driver effects. No dated receipt proves a particular update or setting caused the change. Do not prescribe driver/BIOS/pagefile changes. [Measurements][E9]; [accepted result][E2]; [current plan][E11]. |
| 5 | **MTP catch-up/state behavior** | **Low for acceptance loss as the main regression; medium as an unmeasured stage or branch-reuse risk.** Draft catch-up is not covered by the existing draft-generation timer. The MTP implementation lacks complete prompt-checkpoint serialization of its carryover. | A slow request already matches historical acceptance. Its measured draft-generation counter increment is 307.615 ms of 5,053.31 ms generation, about 6.1%; that stage alone cannot explain 3×. Cold cache-off requests are slow without checkpoint restores. [Context-curve log: 374–422][E5]; [speculative.cpp:2961–3002][C8]; [MTP implementation: 1489–1931][C9]. |
| 6 | **Measurement/protocol artifact** | **Low as an explanation of the entire slowdown; high confidence in concrete reporting defects.** The UI records global rather than per-job request parameters, and aggregates a different decode denominator. Historical/current prompts and generation lengths are not identical. | Independent server timing lines show slow generation, including 861 tokens. Reporting repairs cannot manufacture a 3× engine gain. [benchmark_service.py:309–339][C10]; [long log][E4]. |

Current logs show graph reuse and zero reported graph reallocations; a globally disabled reuse feature is contradicted. Workspace recovery code and fixture success must not be attributed to the installed runtime: the repository contains distinct runtime/workspace trees, and the rebuild is explicitly not byte-identical or production-qualified. [Long log: 545–546][E4]; [engine-source.json][C11]; [recovery record: 83–93][E14]

## 2. Exact change list (file:line, old → new)

Implement the mandatory rows first. Keep historical identities, profiles, receipts, prompts and results immutable. Native diagnostic and restoration rows are conditional and are not preapproved explanations of the regression.

| ID | Exact location | Old → new behavior | Rationale / boundary |
|---|---|---|---|
| C1 | **scripts/runtime/benchmark_service.py:337–339**, BenchmarkManager.run | Record parameters using global PROTOCOL → use the existing per-job protocol created at line 309; compute comparison_key from those actual parameters. | Correct the demonstrable cache_prompt metadata mismatch without changing sent requests or sampling. Leave the inventory/default display at line 141 distinct. [code][C10] |
| C2 | **scripts/runtime/benchmark_registry.py:80–95**; **benchmark_service.py:47–61, 272–297** | Drop native timing detail and pool total output counts → retain raw timings/usage, cache_n, prompt_n/ms, predicted_n/ms/per_second, draft_n/accepted, per-request effective parameters and their hash. Add versioned engine-native decode steps/rates and separate cold/warm/suffix fields. | Llama-specific N−1 semantics belong behind the adapter/explicit timing capability. Do not subtract one for an unrelated backend. Preserve legacy raw_tps under its old definition; add native_decode_tps rather than silently reinterpreting history. [code][C1] [source][C2] [source][C3] [source][C12] |
| C3 | **scripts/runtime/cybertiel_model.py:164–197, 398–405, 438–474**, plus a new finite regression-candidate helper adjacent to managed_candidate_plan | Existing managed verifier accepts only known exact recipes → add an explicit experimental wrapper that validates the canonical parent with the existing verifier, reconstructs the complete child from a finite candidate ID, and compares the complete expected child. | Allow only declared single-parameter changes and diagnostic port 19083. Also define an explicit finite managed candidate identity/config at port 19082 for provisional UI launch, through runtime_plan and managed_profile; the private wrapper alone cannot authorize deployment. Reconstruct and verify the canonical parent/complete child at declaration, preflight and runtime launch. Retain asset/header/projector/DLL/receipt/environment/device/guard checks and guarded_qwen_backend.py:216–224, 249–269. Never remove managed_profile_id, mutate argv after verification, or broadly admit unknown plans. Derive truthful metadata only in new receipts. [code][C13] [source][C14] |
| C4 | **scripts/benchmarks/cybertiel_regression_replay.py — new file**; **scripts/benchmarks/qwen36_performance_screen.py:93–250** | No independent current-profile runner → a thin finite declaration/replay/evaluation/activation/rollback driver. Extract reusable request transport with an optional absolute deadline/connection observer while preserving the old perform contract and defaults; the new fixture adapter supplies its own frozen requests. | Reuse preflight/run_guard, benchmark_guard_options, request-ID/SSE handling, frozen prompt helpers, independent code/context-key checks and existing UI routes. No new benchmark framework or raw unguarded server launcher. Exact interface below. [code][C15] [source][C16] [source][C17] |
| C5 | **scripts/runtime/cybertiel_model.py:46–90** and the new driver's receipt collection | ReBAR observation retains only eligible indices and whole-output hash → add schema-versioned full heap/type flags, device/driver/tool identifiers and hash, alongside effective allowed environment and binary inventory. | Additional observations must not change the old eligibility predicate, silently clear forbidden variables, or rewrite historical receipts. Record current WSL/process/memory/power state in executor evidence. [code][C18] [source][C19] |
| C6 | **scripts/checks/test_cybertiel_regression_replay.py — new file**; extend **scripts/checks/test_benchmark_service.py:129–150, 160–169, 179–209, 217–257** and **scripts/checks/test_cybertiel_prompt_cache.py:11–20, 22–44, 46–49** | No coverage of new wrapper/report/transaction behavior → focused synthetic tests for exact allowed deltas, unchanged parents, native timing semantics, truthful cache metadata, simulated deadlines, guard forwarding, and compare-and-swap rollback conflicts. | No model/host/build in these tests. Extend fixtures; do not reproduce the implementation as the oracle or add a parallel test system. |
| C7 | **deploy/profiles/cybertiel35b-q4xl-mtp-cpuvision-regression-20261112-v1.json — new file**; **deploy/models.json:73–77**; **deploy/runtime/controller-source.json:12–14, 22–24**; corresponding changed copies under **deploy/runtime/recovery-accounting-2026-11-10/**; **deploy/manifest.json:13–18, 31–35, 63** | Existing current identity remains authoritative → stage a new candidate and a coherent descriptor/module set only after isolated qualification; make UI activation provisional and reversible. | Preserve the current CPU17/cache 4096/checkpoints 8 profile and exact prior catalog/descriptor/module bytes. Use the new managed identity **cybertiel-regression-20261112-v1**, with the selected finite recipe and its sealed manifest hash reconstructed exactly by managed_candidate_plan/managed_profile at port 19082. Change only the affected model entry; preserve default and unrelated entries. Regenerate current snapshot pins deliberately, never historical evidence. [code][C20] [source][C21] [source][C48] [source][C49] [source][C50] |
| D0, conditional | **scripts/runtime/cybertiel_model.py:164–197, 240–293, 305–314**; **scripts/runtime/guarded_qwen_backend.py:203–224**; new driver diagnostic adapter | Original binary/receipt pins reject rebuilt diagnostics → a separate diagnostic-only bundle verifier validates the unchanged production parent first, then pins an independently reviewed source tree, compiler/options/dependencies and every candidate member/hash. | Freeze the complete changed-member allowlist and receipt hash before execution. Allow only the new diagnostic switch CYBERTIEL_PERF_DIAGNOSTICS=0 or 1 on that identity, with the pageable switch unchanged. The ordinary model verifier also requires exact environment_overrides at lines 305–314: validate the canonical production parent without the diagnostic switch, then independently validate the complete diagnostic child; do not pass it as a production plan. Forward identical resource/ownership policy. Never alter production receipt constants or reuse the workspace adapter, which rejects benchmark plans. Diagnostic identity cannot be installed or finalized. [code][C43] [source][C44] |
| D1, conditional | **native/llama.cpp/tools/server/server-context.cpp:3911–3915, 4692–4697, 4755–4759, 4932–4955**; **native/llama.cpp/common/speculative.cpp:1511–1525, 1691–1695, 1744–1745, 2961–3002**; **native/llama.cpp/tools/server/server-common.cpp:141–158** | Cumulative/combined stage timings → bounded per-request target decode, existing synchronization wait, queue-yield wall, draft catch-up, draft proposal and verification/sampling observations. Add bounded hashes/shape/cursor observations of MTP carryover and proposals at equivalent cold/restored boundaries, sufficient to test the D3 trigger without exposing prompt content or changing state. | Only after unchanged-binary diagnosis remains insufficient. No extra synchronization, sampler changes or altered timing denominators. Distinguish elapsed wall attribution from GPU kernel time; do not add overlapping intervals as if exclusive. [code][C8] [source][C22] |
| D2, conditional | **native/llama.cpp/src/llama-context.cpp:1541–1577, 2737–2777, 2787–2868**; **native/llama.cpp/src/cybertiel_stream_expert_upload.hpp:19–48**; **native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp:147–247, 387–404**; **native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan.cpp:13374–13404, 13430–13460** | No request-attributed copy/pool/allocation detail → record target/draft microbatch size and actual pool, graph counter deltas, selected-expert copy calls/bytes/source type/waits, selected Vulkan type/heap/fallback/staging facts. | Bounded counters and ≤8 MiB per diagnostic log. Preserve copy order, allocation policy and all environment validation. Instrumented timings cannot qualify a production speedup. [code][C4] [source][C5] [source][C6] [source][C23] [source][C52] [source][C53] |
| D3, conditional correctness repair | **native/llama.cpp/common/speculative.h:98–100**; **native/llama.cpp/common/speculative.cpp:215–217, 1489–1931, 3102–3123**, state interface; **native/llama.cpp/tools/server/server-context.cpp:2781, 4270–4296** | MTP inherits unsupported/no-op state serialization → validated, versioned prompt-boundary MTP carryover capture/restore **only if a restored-versus-cold comparison demonstrates the missing state matters**. | Stage and validate the entire geometry/model/versioned speculative envelope before either target or draft context is restored; introduce an explicit validation success/failure path before the current void set_state call. On rejection use the existing full-prefill fallback with MTP preserved. Capture the required pending_h/verify_h/cursor and proven-required sampler/wrapper state with bounded ownership; validation inside set_state alone would be too late. No generic recovery, target-math change, or wholesale workspace import. Update the public state API and all affected call sites together. [state interface][C51] If safe boundary ownership cannot be established, leave this branch unimplemented and report the limitation. [code][C9] [source][C24] |

**Do not use misleading existing helpers as shortcuts.** The current CPU17 override is applied only to MANAGED_CACHE_NONE; MANAGED_CACHE_NONE_NOCKPT actually remains CPU16. Its name therefore does not define a checkpoint-only A/B. Existing with_prefill_ubatch and with_u512_cpu_layers also encode older CPU26/MTP3 restrictions and do not support the whole requested matrix. Preserve those identities and add explicit recipes. [managed identities: 438–457][C14]; [historical transform restrictions: 1017–1090][C47]

**Preserve the production switches:** CYBERTIEL_STREAM_EXPERT_RELEASE=1 also selects pageable CPU workspace, so switching it off is not a clean page-release experiment. Keep --no-op-offload. Do not introduce an MoE cache, arbitrary GGML_VK_* overrides, graph-reuse disablement or workspace-runtime substitution. [code][C5] [source][C6] [source][C7] [source][C19]

## 3. Ordered executor phases and decision gates

### Implementation preparation and exact command contract

The following interface is **new work specified by this plan**, not an existing command. Implement C1–C6 and its finite recipe manifest before invoking it. From the repository root, on the separately authorized Windows executor:

~~~powershell
$py = 'D:\Codex\strata\candidate-0.1.52\control\python\python.exe'
$runner = 'libs/strata-workbench/scripts/benchmarks/cybertiel_regression_replay.py'
$run = 'D:\Codex\strata\benchmarks\2026-11-12\cybertiel-regression-replay-v1'
& $py -B $runner declare --output $run
$manifest = "$run\manifest.json"
& $py -B $runner prepare-inputs --manifest $manifest --execute
& $py -B $runner run --manifest $manifest --phase host --arm as-is --execute
& $py -B $runner evaluate --manifest $manifest --phase host
~~~

Use the executor's actual Toronto date and a new run suffix if executing later; never overwrite an existing directory. These are future commands, not requests for this research environment to access those drives.

The complete proposed contract is:

- **declare --output PATH**: freeze identities, before bytes, fixture-construction rules, exact parameter deltas, arm order, thresholds and time budgets; write an unsealed manifest without starting a model.
- **prepare-inputs --manifest FILE --execute**: one guarded P process, tokenizer-only preparation for the three new core fixtures; freeze all final request bytes/hashes and expected raw counts, seal the manifest, and retire the process. No completion request or performance measurement. All later runs require the seal.
- **schedule --manifest FILE**: print the exact finite run IDs, commands, parents, workloads, order and eligibility conditions without model execution.
- **run-all --manifest FILE --execute**: follow the ordered schedule below; persist each decision and resume at the first unfinished eligible position. Stop safely at a blocked host-maintenance boundary; rerunning this command never repeats completed or failed positions.
- **run --manifest FILE --phase ID --arm ID --execute**: execute only an emitted scheduled block. A block can contain separately guarded positions; a position is the bounded unit, not a whole phase. No implicit parent changes.
- **evaluate --manifest FILE --phase ID**: report passed, rejected, blocked or inconclusive from immutable evidence.
- **activate --manifest FILE --candidate ID --validation-only**: transactionally select a qualified candidate for UI validation; retain a rollback receipt.
- **run --manifest FILE --phase ui --suite prompt-cache-v1|speed-v1 --execute**: invoke the existing authenticated controller suite with fixed sample counts.
- **finalize --manifest FILE --receipt FILE**: retain the provisional candidate only if all final gates passed; otherwise refuse and roll back.
- **rollback --receipt FILE**: exact restoration described in §5.

After declaration and guarded input preparation, the exact one-shot/resume commands are:

~~~powershell
& $py -B $runner schedule --manifest $manifest
& $py -B $runner run-all --manifest $manifest --execute
~~~

The driver must materialize this **finite registry**; unknown IDs, unlisted deltas and extra requests fail closed:

| Order / phase | Exact arm IDs | Fixed parent/control and workload expansion |
| --- | --- | --- |
|preparation / prepare-inputs | fixed command only | P on private port 19083; at most four tokenizer calls each for coding-8k fallback, coding-12k and cache-8k, then immutable request bytes. Existing exact historical/15K inputs are never resized. |
|0 / host | as-is, wsl-stopped, rebooted | H + historical-8k, one position per host state; use the same predeclared coding-8k fallback in all three if historical bytes are unavailable. Host shutdown/reboot is performed at the explicit maintenance boundary, never by killing workloads automatically. |
|1 / baseline | historical-8k, current-8k, current-12k, current-cache-8k-initial, current-cache-15k-initial | H + historical-8k; P + coding-8k and coding-12k; then P cold/repeat on both cache fixtures. All P gates must pass before Phase 2. Historical arm remains unavailable if its hash cannot be recovered. |
|2 / mtp | unchanged | P + mtp-reuse-15k: three same-process requests, cold / identical /9K branch; existing counters only unless later diagnostics qualify. |
|3 / threads | t12-b12, t8-b12, t8-b8 | First two compare with P; t8-b8 compares with t8-b12. Each block expands coding-8k and coding-12k into separately owned positions. |
|4 / ubatch | u256 | P control; only target ubatch 512→256; both coding workloads. |
|5 / placement | cpu16, cpu18 | P control; only CPU gate/up layer count; both coding workloads. |
|6 / checkpoint | step2048 | P control; explicit 8192 versus 2048; branch-boundary-9k and branch-intramessage-9k, plus both identical-cache cases and coding nonregression. No 4096 arm in this plan. |
|7 / cache-capacity | cache8192 | P control; 4096 versus 8192; multi-conversation-16 only if the 4 GiB control proves eligibility; then identical-cache/coding nonregression. |
|8 / diagnostics | retained-vs-rebuilt, rebuilt-off-vs-on, state-restore | Gated D0–D2 controls in that order; state-restore exists only if D3's trigger and safe implementation are satisfied. Never a production candidate. |
|9 / combined | combined-qualified | P versus a newly frozen combination of individually qualified changes; coding-8k/coding-12k. |
|10 / cache-validation | current-cache-8k, current-cache-15k, candidate-cache-8k, candidate-cache-15k | Same-process cold/repeat per frozen cache workload; current=P, candidate=combined-qualified or the sole qualifying candidate. |
|11 / vision | candidate-image | Qualified placement candidate versus P on the existing frozen real-image assertion; unavailable fixture blocks placement promotion. |
|12 / ui | suite option only | prompt-cache-v1, then speed-v1; provisional activation, then finalize or rollback. |

Each tuning block first performs one screening A/B per coding workload. Only a guard-clean, correct screen meeting the predeclared primary benefit and secondary nonregression thresholds expands into **fresh A/B,B/A** at both depths. Cache-specific blocks use the same fresh paired rule for their primary branch sequence. Failed positions are retained and never rescheduled. Select the largest qualified paired-geometric primary benefit; ties within 1 percentage point choose fewer changed settings, then greater minimum dedicated headroom. Combined changes require a new complete qualification; no multiplication of individual gains. Host/baseline screens cannot themselves establish a new tuning gain. The 1 GiB reserve and all other guards apply before every position.

**Finite workload IDs:** historical-8k; coding-8k; coding-12k; cache-8k; cache-15k; mtp-reuse-15k; branch-boundary-9k; branch-intramessage-9k; multi-conversation-16; real-image. Declare construction rules, correctness and request sequence; prepare-inputs freezes exact bytes/hashes before any measured arm. Record actual templated counts from the first execution of each frozen request and require exact equality across subsequent arms. Do not estimate native prompt counts from raw tokenizer counts. The capacity sequence is 12 distinct 15K conversations followed by revisits to the first 4 in fixed order; it is ineligible for 8192 if that bounded control does not produce a reusable eviction. The MTP sequence uses a separately frozen 15K coding/retrieval fixture and reports state observations as unobserved until instrumentation exposes them.

| Position type | Maximum requests | Per-request wall deadline | Total action deadline |
| --- | ---: | ---: | ---: |
| Input preparation: tokenizer calls only |12 maximum |30 s |600 s |
| One coding throughput request or image request |1 |600 s |900 s |
| Cache cold/repeat or seed/branch pair |2 |180 s |600 s |
| MTP cold/repeat/branch sequence |3 |600 s |2100 s |
| Cache capacity cycle |16 |180 s |3300 s |
| Existing UI job |2 or 3 |180 s |3600 s job limit |

All non-UI totals are within the existing 60–3600-second bounded guard interface; startup 90 seconds and telemetry watchdog remain separate and unchanged. A sequence stops on its first failed request. Diagnostics inherit the budget of the workload being observed. Extra retries or requests cannot be appended to fill the cache or improve an aggregate.

Keep secrets in the existing protected credential mechanism, never arguments or manifests. Reuse guard.preflight and run_guard with benchmark_guard_options using the position budget above. Each throughput position contains **one** 8K or 12K request, with a **600-second total request wall deadline** and a **900-second action deadline**. Keep the existing 90-second startup timeout, 0.25-second telemetry and 1-second freshness watchdog. A socket timeout is not a total stream deadline: reuse the service's close-socket watcher pattern. This predeclared manual budget avoids censoring the 5,215-token historical workload merely because 24 tok/s needs about 217 seconds of decode. UI budgets remain 180 seconds/request and 3600 seconds/job. No automatic timeout extension or repeated retry. [code][C15] [source][C16] [source][C25]

**Freeze two separate protocol tracks.**

1. Manual historical/performance track: unchanged target temperature 0.6, top-k 20, top-p 0.95, min-p 0, repeat 1, presence/frequency 0, seed 42, thinking enabled, max 8192, greedy MTP proposals, draft maximum 2 and draft ubatch 32.
2. Existing UI track: preserve its temperature 0/top-k 1/top-p 1/seed 42 and all other existing suite settings. Never compare its aggregate directly with the historical coding protocol. [code][C17] [source][C26]

**Freeze workloads before treatment results.** The existing helper calibrates with live /tokenize calls (qwen36_performance_screen.py:121–144), so this happens only inside prepare-inputs. Use its deterministic record-count adjustment with at most four calls per new core fixture and a raw-token tolerance of ±128; failure to converge ends preparation without measurement. Hash the frozen byte strings once. Derive the branch/capacity variants from the frozen 15K source using predeclared edits, and record their actual templated counts on first use; never recalibrate per arm. [code][C17]

- Reconstruct the historical interval-continuous-domain-v2 request using its retained fixture/helper chain; require SHA256 **f3286d42023b536b820c3434e3e893f835b610d6ffdf16f30fd8717364333350**, 8,348 pre-template tokens and 8,538 actual prompt tokens. Existing code expects a private intervals fixture; if the executor cannot recover/reconstruct the exact bytes and verify the SHA, mark historical reproduction unavailable. Do not substitute a new prompt and call it the historical run.
- The tuning coding-8k workload uses the exact historical request if available; otherwise prepare a distinct coding/retrieval fixture targeted to 8,192 raw tokens (±128) with the same independent oracle and sampling. Label that fallback ineligible for historical-reproduction claims. Freeze the choice for the whole matrix.
- Prepare a separate 12K coding fixture, targeted to 12,288 raw tokens (±128); record its actual templated count separately and use exactly those bytes across arms. The workload label refers to the raw-token target, as the retained “8K” request actually contains 8,538 templated prompt tokens. Preserve the independent interval/context-key oracle and sampling. Do not widen the old 8192-only domain-candidate contract.
- Use the existing UI 15K cache prompt unchanged: expected prompt SHA **350450667b15c27b852fa36abc0741866733cd8c822666e7cc61cd6209f99c22**, actual 15,198 tokens. Prepare and freeze a separately targeted 8,192-raw-token cache fixture (±128); label it a new test unless the original 7,995-token recipe is recovered.
- Cold throughput means a fresh owned process or explicitly verified empty state, cache_prompt=false and cache_n=0. Cache tests intentionally keep the same owned process for cold/repeat. Preserve full context capacity 131072 throughout. [code][C17] [source][C27] [source][C28] [source][E2] [source][E7]

### Phase 0 — Host precondition, one host intervention at a time

Freeze source/module/binary/model/projector/profile hashes, allowed environment, Windows/driver/power fingerprint, Vulkan properties, initial available RAM/commit, dedicated/shared GPU usage, WSL state and relevant consumers. Check exclusive ownership and both disk floors before any load.

On the executor only, the existing read-only WSL report is:

~~~bash
python3 -B tooling/wsl-memory/wsl_memory.py report
~~~

Run the **H** historical CPU16/cache-off recipe as-is if strict admission permits. Then, at an authorized idle boundary, orchestrate from Windows outside WSL, stop WSL and repeat the identical H workload:

~~~powershell
wsl --shutdown
& $py -B $runner run --manifest $manifest --phase host --arm wsl-stopped --execute
& $py -B $runner evaluate --manifest $manifest --phase host
~~~

WSL shutdown ends all Linux processes; do not destroy active sessions or stop unknown workloads to satisfy a benchmark. If the idle precondition is unavailable, record the arm as blocked. Do not attempt privileged cache-drop substitutes, alter .wslconfig/reclaim policy, change power plans, or clear unrelated caches. If WSL-stop does not recover performance, a separately recorded maintenance reboot is a distinct final host arm, with WSL still stopped and no additional interventions. [tooling/wsl-memory README: 9–50][C29]

**Gate:** compare the same frozen workload/binary/settings before and after. Recovery toward §4's historical gate supports a host-condition effect, but not specifically “WSL caused it” if other conditions changed. Comparable clean conditions without recovery weaken that limited explanation. Record initial RAM against the historical 25,468,432,384 B and initial GPU residency; a guard-safe but substantially different host is not a matched historical host.

### Phase 1 — Exact baseline and current-profile preservation

Use:

- **H:** accepted CPU16, cache 0/checkpoints 0, batch/ubatch 512, threads 16/12, none load, MTP2; change only verified asset paths and owned private port 19083.
- **P:** current CPU17, cache 4096/checkpoints 8, default checkpoint spacing 8192, otherwise the retained current recipe.

Run H to classify historical recovery and P to establish the production comparison baseline, including cache checks. **H versus P is not an isolated cache or placement experiment** because both change; do not infer causation from that comparison.

If H is fast but fails resource admission/retention, it is rejected as an installable profile. If P passes the current cache contract, retain it while testing candidates. If P fails under the attempted host condition, stop candidate tuning, retire owned processes and preserve the failure. Do not continue toward a faster but less safe profile.

### Phase 2 — MTP attribution with MTP preserved

**The user's preservation constraint overrides HANDOFF §11's proposed MTP-off control. Do not disable MTP.**

Use per-request deltas of existing draft counters/timers and target timings. Compare cold and restored executions with the same prompt/protocol, including a 9K branch. Record accepted/generated draft counts, mean accepted length, suffix length and graph reuse/reallocation deltas. A cumulative draft timer must be differenced at request boundaries.

If existing logs cannot distinguish target work from catch-up/synchronization, mark that attribution unresolved for the bounded D1/D2 branch below. Do not change sampling, p-min, draft depth, or draft ubatch in this initial recovery matrix. Existing evidence does not justify a proposal-generation optimization as the main fix.

Treat the MTP checkpoint gap separately: get_state/set_state is unsupported for this driver, pending_h is consumed during catch-up, and begin() does not restore it before that catch-up. Compare valid restored versus cold driver/proposal observations before invoking D3. Target verification still checks draft proposals, so do not assert output corruption. [code][C8] [source][C9] [source][C24]

### Phase 3 — Thread policy, without hiding two-knob changes

Against unchanged P, independently compare --threads 16→12 and 16→8, leaving --threads-batch 12. Compare **8/12 → 8/8** separately to isolate batch threads. This covers the requested 16/12, 12/12, 8/8 policies with an explicit 8/12 bridge.

Record actual target/draft microbatch sizes and selected pools where already exposed; otherwise mark those fields **unobserved**, to be resolved by D2 if needed. Source analysis shows that multi-token MTP verification can use batch threads during decode. Do not add CPU affinity, NUMA policy or priority changes. Reject any arm that fails correctness, cache, resource or throughput gates. Keep results independent; no thread winner becomes the implicit parent of Phase 4. [code][C45]

### Phase 4 — Ubatch only

Compare P's --ubatch-size 512 with 256. Keep --batch-size 512, placement, threads, MTP and cache identical. Measure cold prefill and ≥512-token natural decode at both depths, plus memory extrema.

Do not try 1024/2048 as the initial recovery candidate: the repository already records the faster 1024 attempt failing the unchanged dedicated-memory reserve. No throughput gain overrides that failure. [evidence][E8]

### Phase 5 — CPU placement only

Compare P CPU17 with CPU16 and CPU18. Only the gate/up expert layer regex changes: blocks 0–16 →0–15 or 0–17. All down projections, integrated MTP head, BF16 CPU vision, weights and experts remain intact.

Require truthful effective metadata and measured buffers. The historical CPU16 configuration had only 19,587,072 B beyond its mandatory 1 GiB reserve at the retained peak, so reject CPU16 on any reserve/shared-growth violation regardless of speed. CPU18 may improve headroom but must earn its performance tradeoff; do not assume extra CPU placement is free. [evidence][E2] [source][E8] [source][C14]

### Phase 6 — Checkpoint spacing and branch reuse

Compare --checkpoint-min-step **8192 → 2048**; keep checkpoint count 8/cache 4096 and every performance setting at P. The finite registry deliberately omits 4096 rather than leaving an optional arm for the executor to invent.

Use two distinct 15K/9K-branch cases: an edit near a **user-message boundary**, and an edit **inside one long message**. Record actual checkpoint positions, restored prefix, newly evaluated suffix, TTFT, memory and MTP counters.

The flag is a minimum spacing among eligible checkpoints; it does not create checkpoints every 2048 tokens inside an arbitrary long message. Keep 2048 only if the boundary case actually restores a nearer checkpoint and passes the branch-benefit rule in §4; disclose the intra-message limitation. Do not add a periodic-checkpoint engine feature to this recovery task. [server-context.cpp:4502–4581][C30]; [flag definition][C54]

### Phase 7 — Cache capacity only, conditionally admitted

Compare --cache-ram 4096 → 8192 MiB only after a predeclared multi-conversation cycle demonstrates actual cache allocation, eviction and a subsequently reusable missed state at 4096. A single identical repeat or a 9K/15K branch is insufficient: the slot-selection path may not save that old branch, and --parallel 1 normally leaves no idle slot after launch. Leave cache-idle-slots unchanged. [slot selection: 1845–1863][C31]; [idle caching: 3071–3086][C46]; [server-task.cpp:1756–1915][C32]

For 8192 admission, require the fully exercised 4096 control to leave **at least 10 GiB available RAM and 10 GiB commit headroom**: the existing 5 GiB runtime floor plus 4 GiB potential extra payload plus a proposed 1 GiB transient margin. The unchanged live guards remain authoritative. If this prerequisite fails, skip 8192 and keep 4096.

The cap includes checkpoint copies within stored entries, not all live-slot checkpoints, token-container overhead or transient/process memory. Require actual additional hits and the branch-benefit rule; otherwise retain 4096. [server-task.h:721–728][C33]; [server-context.cpp:2769–2781][C34]

### Bounded native diagnostic branch — only if recovery remains unexplained

After the unchanged-binary and configuration phases, implement D0–D2 only when their missing attribution prevents a decision. The original verifier rejects new DLLs, so the diagnostic-only receipt adapter is a prerequisite, not an exemption. Obtain the original build's toolchain/options/dependency provenance; if it cannot be reproduced and independently pinned, mark this branch unavailable instead of accepting the generic recovery rebuild. Use the runtime tree, a separate receipt-pinned diagnostic bundle and an uninstrumented same-source build control. Do not substitute the workspace tree or replace the installed binary.

First compare the rebuilt control with the retained bundle; a build-induced difference invalidates attribution across those binaries. Then compare diagnostics disabled/enabled on the identical rebuilt bundle. A >2% matched throughput perturbation makes its timing conclusions ineligible for performance acceptance; retain only clearly labelled qualitative observations.

Use observations to close hypotheses, not to launch an unlimited tuning search:

- Zero/insignificant expert-copy traffic or no mapped-source activation rejects an expert-release repair.
- Significant target/CPU time directs interpretation of the already-declared thread/ubatch arms.
- Changed actual allocation tier or large waits retains the Vulkan/host hypothesis; do not change driver, ReBAR or synchronization policy without a separately specified causal remedy.
- Only a demonstrated prompt-boundary MTP state mismatch activates a D3 diagnostic prototype and dedicated cold/restored correctness checks. No mismatch means no restoration patch. This diagnostic identity remains non-installable: its evidence can establish a separate correctness defect, but this bounded regression plan does not silently authorize a new production engine bundle.

If no predeclared safe candidate qualifies, end **unresolved**, restore P, and deliver the request-correlated attribution and eliminated hypotheses. Do not invent an allocation or kernel patch to force a success status.

### Final combination and provisional UI qualification

First screen candidates with one matched A/B per workload; only promising, guard-clean candidates receive two fresh interleaved pairs **A/B, B/A**. Every scheduled position must pass correctness and guards. Compute qualification performance from the predeclared fresh pairs and report the screening pair separately; preserve all failures. Do not replace failed positions with retries or select only a fast repeat.

Only then construct one explicitly named combined candidate from independently qualified changes. Treat this as a **new combined experiment**, not another single-variable result. Compare it freshly with P at 8K/12K and rerun cache tests.

Stage it with activate --validation-only. The UI phase sends the existing route's exact payloads through protected in-memory credentials:

~~~json
{"models":["cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp"],"suite":"prompt-cache-v1","samples": 2,"confirm":true}
~~~

~~~json
{"models":["cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp"],"suite":"speed-v1","samples": 3,"confirm":true}
~~~

Require idle/unloaded state and the existing controller benchmark gate. Run the cache suite first, then speed. A guarded speed abort is a retained failure, not permission to relax the threshold. Finalize only after all required gates close; otherwise execute the saved rollback transaction. [benchmark_service.py:196–224][C35]; [model_controller.py:478–515][C36]

## 4. Validation matrix and pass/fail thresholds

Every command below uses the new driver contract implemented in §2. The schedule command emits all expanded exact invocations; run-all executes them in order. Evaluation must retain all ordered raw samples, source/engine/workload/protocol hashes and the unchanged guard-policy revision.

| Test | Exact invocation / declared arm | Pass criterion | Fail / ineligible criterion |
|---|---|---|---|
| Focused source verification | & $py -B -m unittest discover -s libs/strata-workbench/scripts/checks -p test_cybertiel_regression_replay.py; repeat with test_benchmark_service.py and test_cybertiel_prompt_cache.py | Synthetic tests pass; historical parent recipes unchanged; unknown changes rejected; exact deadlines/CAS/metric semantics verified. | Any failure blocks execution. Existing guard/backend checks are added only where affected; no model invocation in source checks. |
| Historical replay | & $py -B $runner run --manifest $manifest --phase baseline --arm historical-8k --execute | Exact historical prompt/hash/protocol; natural correct ≥512 output tokens; native metrics retained. **Near-historical recovery gate:** pooled decode≥66.40 tok/s and prefill≥695.09 tok/s, both 90% of retained reference, with all guards. | Missing frozen input/hash, insufficient output, failed correctness or any guard makes reproduction unqualified. Passing 90% does not authorize claiming literal 74/772 as measured. |
| Current profile control | & $py -B $runner run --manifest $manifest --phase baseline --arm current-8k --execute; same with current-12k | P independently passes strict guards, cold-state requirements and correctness. Preserve observed baseline rates, not handoff suffix rates. | Control failure blocks comparison. |
| Cold 8K/12K prefill | & $py -B $runner run-all --manifest $manifest --execute; use its exact scheduled coding-8k/coding-12k positions | cache_n=0; recorded processed prompt_n equals actual prompt count; same request bytes within each comparison. Candidate pooled prefill≥control at each depth. | Cached/suffix results cannot count as cold; missing timing or lower accepted prefill rejects a general throughput win. |
|8K/12K decode | Same arm command, one depth per owned arm | predicted_n≥512; finish=stop; independent code/context-key pass; IDs/counts consistent. Gain claim requires ≥5% pooled **and** paired-geometric native decode improvement at each depth across fresh A/B,B/A. | Truncation, short output, changed prompt/sampler, any failed position or guard rejects the claimed complete-run gain. Preserve partial timings separately. |
| Comparison stability | & $py -B $runner evaluate --manifest $manifest --phase combined; the same fixed rules apply to every earlier phase | At each workload, max(control native TPS)/min(control native TPS)≤1.05; no individual candidate/control ratio<0.95 for a claimed general gain. | If controls are noisier, label inconclusive. Do not add a repeat block to this sealed schedule or selectively replace a position; finish inconclusive and retain the controls. |
|8K cache cold/repeat | & $py -B $runner run --manifest $manifest --phase cache-validation --arm current-cache-8k --execute; also candidate-cache-8k | Cold TTFT≤33.365 s; warm TTFT≤0.200 s; candidate warm≤matched control+0.050 s; correct responses and ≤8 newly evaluated tokens on identical repeat. Also report request wall time. | Lost prefix reuse, wrong response, or budget breach rejects promotion. 33.365 s is a proposed 10%-margin ceiling derived from the older 30.331 s wall observation, not an asserted historical TTFT. |
|15K cache cold/repeat | & $py -B $runner run --manifest $manifest --phase cache-validation --arm current-cache-15k --execute; also candidate-cache-15k | Frozen 15,198-token prompt; cold TTFT≤84.236 s; warm≤0.200 s and≤control+0.050 s; ≤8 new tokens; correct outputs. Retain raw cold/warm rows. | Any cache regression or hidden full reprocessing rejects promotion. 84.236 s is 10% above observed 76.578 s. Do not require a fixed cold/warm ratio: faster cold prefill can legitimately reduce that ratio. |
| MTP behavior | & $py -B $runner run --manifest $manifest --phase mtp --arm unchanged --execute | MTP enabled, draft_max2/draft_ubatch 32, unchanged sampler; nonzero draft activity; acceptance/counters measured per request. Paired candidate acceptance no more than 5 percentage points below matched control. | Disabled MTP, changed sampling, malformed counts or excessive paired decline rejects candidate. Do not require every different prompt to reach 73% acceptance. |
| Checkpoint branch benefit | & $py -B $runner run --manifest $manifest --phase checkpoint --arm step2048 --execute, with declared 8192 control | Boundary-case TTFT≥15% lower than matched control, fewer suffix tokens/nearer checkpoint, identical-repeat cache gates pass, intra-message TTFT≤1.05×matched control, no correctness failure, and coding decode/prefill each≥0.95×control. | No nearer eligible checkpoint or no benefit: retain 8192. Report intra-message limits explicitly. |
| Cache-capacity benefit | & $py -B $runner run --manifest $manifest --phase cache-capacity --arm cache8192 --execute, only after eligibility |10 GiB available/commit prerequisite after exercised 4 GiB control; additional measured hits; ≥15% improvement in predeclared branch-cycle total TTFT; coding decode/prefill each≥0.95×control; identical-repeat and all memory gates pass. | No 4 GiB eviction/miss, no extra hits, insufficient headroom or benefit: keep 4096. |
| UI cache | & $py -B $runner run --manifest $manifest --phase ui --suite prompt-cache-v1 --execute |2/2 scheduled, accuracy 1.0, proper per-job cache flag, same prompt hash, warm≤0.200 s, guard-clean retirement. | Partial/failed/misreported suite blocks finalization. |
| UI speed | & $py -B $runner run --manifest $manifest --phase ui --suite speed-v1 --execute |3/3 natural completions under existing 180-second request/3600-second job bounds, no guard event, correct timing identity/retirement. Report as UI raw performance, not coding correctness. | Guard refusal/abort is blocked or failed qualification. Do not force completion, count 0/3 as a rate or use longer manual limits. |
| Resources and lifecycle, every arm | Included in every run; evaluated before performance | C:≥15 GiB; runtime drive≥15 GiB+estimate. RAM/commit≥8 GiB admission, ≥5 GiB live. Dedicated headroom≥1 GiB. Shared growth≤256 MiB and not>128 MiB for≥0.5 s. Fresh valid telemetry and exact owned retirement. | Any violation fails the arm regardless of TPS. Missing retirement or telemetry stops the sequence. |

For a **headroom-only** candidate, do not call it a speed upgrade: require correct/cache-safe operation, no more than 5% decode or prefill regression at either depth, and at least 256 MiB greater minimum dedicated-GPU headroom on the matched workload, with no greater shared-growth peak. Keep it out of automatic throughput promotion; report its tradeoff explicitly.

The recipe keeps 131072 configured context. Testing 8K/12K/15K occupied prompts does not qualify near 131072 occupied context, broad quality, sustained unrelated workflows or every vision workload. Because CPU placement changes can affect vision headroom, retain the existing frozen real-image assertion when a placement candidate is considered for finalization; missing image input leaves that candidate provisionally unqualified. [Historical qualification boundaries: 14–39, 77–104][E15]

## 5. Guard and rollback analysis

### Guard preservation

No row in the implementation plan changes the policy values or bypasses its callers.

- **Strict benchmark policy remains separate from interactive emergency settings.** The UI HostMonitor constructs the default Policy, which enforces 8 GiB admission/5 GiB runtime RAM and commit. The recorded 200,000,000-byte interactive emergency limits are not a replacement for that outer monitor. The guarded backend rejects interactive overrides of a benchmark. [benchmark_service.py:74–86][C37]; [Policy: 205–304][C38]; [guarded_qwen_backend.py:268–269][C39]
- **Dedicated reserve:** for 21,458,059,264 B GPU total, retain at least 1,073,741,824 B free; sampled dedicated usage must be≤**20,384,317,440 B**. Use actual reported total on execution, not a guessed 20 GiB conversion.
- **Shared growth is a delta from the immutable initial reference.** Cache pass: 105,230,336→121,593,856 B, growth 16,363,520 B. Speed failure: 164,970,496→1,236,783,104 B, growth 1,071,812,608 B. These adapter-wide measurements prove the guard violation, not model-attributed spill. Do not rebase the strict benchmark reference or use adaptive interactive feedback to make an arm pass. [evidence][E12] [source][E13] [source][C38]
- **Paging/error/telemetry:** preserve the 2-second sustained paging rule, 0.25-second sampler, 1-second freshness, mandatory event telemetry and WHEA/display/System-error handling. Hard-fault reads alone do not prove swapping. [Policy: 241–304][C38]
- **Storage:** preserve 15 GiB C: and 15 GiB+estimated output on the runtime drive; the UI estimate is at least 3 GiB. Never lower the admission estimate to evade the check. [code][C10] [source][C35]
- **Ownership:** preserve exact PID/creation-time/executable/argv identity, suspended-spawn/private-Job ownership, controller gate, foreign-process/port rejection, cancellation and positive action/telemetry/backend retirement. Unknown identity or concurrent work means stop, not process-name killing. [run_guard/preflight: 524–830][C15]
- **Cache sizing:** treat the cache cap as payload accounting, not whole-process admission. Account for live checkpoints and transient state, while keeping all existing guard limits.

### Exact rollback transaction

Implement and retain an activation receipt containing full before/after hashes and the exact saved bytes of the target catalog entry, profile, changed runtime modules, descriptor and relevant current deployment manifest. Use an exclusive temporary file, flush/fsync and atomic replace; apply the existing unrelated-entry/default preservation checks. No before file or historical receipt is overwritten. [promote_cybertiel.py:29–39, 90–100][C20]

Rollback triggers: any resource/ownership failure, wrong request or payload identity, cache/correctness regression, failed UI gate, invalid instrumentation, unqualified combined candidate, or unexpected deployment drift.

~~~powershell
& $py -B $runner rollback --receipt "$run\activation.json"
& $py -B libs/strata-workbench/scripts/runtime/restore_strata.py --target 'D:\Codex\strata' --verify-only --json
~~~

The rollback subcommand must, in order:

1. Cancel only its recorded current benchmark ID; await the owned callback, telemetry and backend retirement. Use the existing owned supervisor for controller shutdown when a module/catalog transaction needs it.
2. Verify the recorded after-hash of **every file that restoration would overwrite**: live catalog, profile, descriptor/modules, repository deploy/ snapshot files, manifest and source pins. On any mismatch, preserve concurrent changes and fail closed; do not overwrite them.
3. Restore the saved current CPU17/cache 4096/checkpoints 8 profile binding and changed modules/descriptor coherently while the controller is stopped. Restore the affected deploy/ snapshot files and their exact matching deploy/manifest.json/controller-source pins as well, or verify from the intact saved rollback snapshot; do not compare old live bytes against candidate pins. Preserve unrelated/default entries and untouched deployment files, credentials, model files and original runtime DLLs.
4. Verify every restored hash and listener/owned-worker state; leave the model unloaded. Retain failed evidence and emit the final rollback receipt.

POST /v1/retire unloads the backend and marks the controller retiring; it does **not** prove the controller process exited. Also, promote_cybertiel.py has no cache-none rollback selector, and restore-profile.ps1 targets a different model. Do not use either as a substitute. [model_controller.py:542–548][C40]; [promote_cybertiel.py:44–48, 84–89][C20]

The verify-only command verifies the control layer, not engine performance. Do not call snapshot_deployment.py --json a read-only audit: its current line 204 writes the manifest even without --write. Use the explicit verify-only branch and deliberate snapshot updates. [restore_strata.py:318–336][C41]; [snapshot_deployment.py:193–204][C42]

## 6. Risks and falsification

| Hypothesis / risk | Result that would disprove or materially weaken it | Required response |
|---|---|---|
| WSL/clean-host state explains the whole 3× loss | Exact-input/unchanged-binary replay remains slow after separately recorded WSL-stop and maintenance reboot, with comparable available RAM, competing workload and GPU conditions. | Mark the tested host-state explanation weakened. Do not claim all scheduler/OS causes excluded, especially when historical host fingerprints remain missing. |
| Vulkan allocation or synchronization dominates | Actual allocation tier/heap/fallback and transfer/wait observations match a fast control, while measured CPU/target work accounts for the gap. | Reject a speculative Vulkan fix. Conversely, different inventory indices alone never confirm it. |
| CPU expert reupload/refault loop dominates | Copy callback counts/bytes are zero or too small to account for latency; sources are private and mapped-release branch count is zero. | Do not alter upload/page-release policy or enable a new MoE cache. |
| MTP acceptance loss is the primary cause | Already weakened by 25.13 tok/s with 73.529% acceptance and mean 2.47. | Keep MTP and sampling; distinguish catch-up/verification cost from proposal quality. |
| Missing MTP checkpoint carryover causes a branch problem | Restored and cold state/proposal observations match, with no acceptance/correctness defect, at the implicated boundary. | Do not implement D3 for this regression. If a mismatch exists, qualify its remedy independently; it still does not explain cold cache-off slowdown. |
| Reporting alone explains the slowdown | Native predicted_per_second and raw server timings remain 20–25 tok/s after metadata/denominator repair. | Reporting fix is necessary for evidence, not a performance win. |
| Driver/power change is causal | Comparable retained driver/OS/power evidence shows no change, or a fast and slow matched arm shares those conditions. | Lower this hypothesis. With missing historical fingerprints, leave it unknown; do not change drivers speculatively. |
| Smaller checkpoint spacing helps arbitrary 9K edits | No eligible nearer checkpoint exists for the intra-message case; suffix work/TTFT does not fall. | Keep the old spacing unless the separately labelled boundary use case qualifies. |
| More cache RAM helps | No reusable eviction under 4 GiB, no additional hits under 8 GiB, or no measured branch-cycle benefit. | Retain 4 GiB. |
| A new build/instrumentation is behavior-neutral | Same-source rebuilt control differs materially from the retained bundle, or diagnostics perturb throughput by>2%. | Do not attribute timing changes to the diagnosed stage or count the diagnostic build as a production upgrade. |
| A winning independent change remains good when combined | Fresh combined A/B,B/A fails any correctness, cache, performance or resource gate. | Reject the combination; preserve independent evidence and restore P. |

The new runner must end in one explicit state: **near-historical recovery measured**, **smaller qualified improvement measured**, **guard-blocked**, or **unresolved after the bounded matrix**. Each state includes all failed arms and its exact installed-profile/retirement status. No open-ended “try something else” loop, fabricated execution result or automatic guard weakening is permitted.

## 7. Non-goals and claims policy

- Preserve **UD-Q4_K_XL, all experts, 131072 configured context, target/draft Q8 K/V, integrated MTP, draft maximum 2, draft ubatch 32, target sampling and greedy draft sampling**. Preserve BF16 vision and its current CPU placement. No quantization downgrade, expert pruning, context reduction, KV precision reduction, MTP-off arm, thinking/output-cap reduction or sampler workaround.
- Keep the cache-enabled production recipe as the rollback anchor. Cache-off is a historical diagnostic comparator only; no successful plan ends by discarding the 15K 76.578→0.157 s cache benefit.
- No weakening of RAM, commit, dedicated/shared GPU, paging, telemetry, environment, authentication or exact ownership checks.
- No unreviewed driver/OS/power/BIOS/pagefile tuning, broad process termination, global cache flushing, MoE-cache addition, graph-reuse disablement, or importing workspace recovery into the runtime.
- Do not report **74/772 tok/s as current** from old evidence, the 90% recovery gate, a UI aggregate, a short/truncated answer or an instrumented build. Publish actual new rates, raw counts/times, prompt sizes, protocol, host condition, repetitions and uncertainty.
- Label historical, measured-current, derived and proposed quantities separately. A corrected report or source test is not a model-performance measurement; a guard abort is not a completed benchmark.
- This plan concerns regression recovery at the specified occupied depths. It does not establish near 128K occupied-context performance, universal quality, broad vision parity or sustained stability across unrelated workloads.
- The current research task ends with this plan. All implementation and host execution described above belong to the separate executor; nothing here is a claim that those actions have occurred.

[E1]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/historical/accepted-2026-11-08-timings.txt#L7-L9
[E2]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/historical/accepted-2026-11-08-result.json#L12717-L12910
[E3]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/manual/cache-off-cpu16-stderr.txt#L371-L378
[E4]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/manual/long-decode-cpu16-stderr.txt#L542-L547
[E5]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/manual/context-curve-stderr.txt#L374-L422
[E6]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/manual/context-curve-stderr.txt#L388-L464
[E7]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/ui/prompt-cache-summary.json
[E8]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/operations/2026-11-12-prompt-cache.md#L17-L83
[E9]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/measurements.json
[E10]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/historical/accepted-2026-11-08-result.json#L1-L165
[E11]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/manual/cache-off-cpu16-plan.json
[E12]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/ui/prompt-cache-telemetry.json
[E13]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/handoff/2026-11-12-cybertiel-performance/evidence/ui/speed-v1-failed-telemetry.json
[E14]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/operations/2026-11-12-recovery.md#L83-L94
[E15]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/docs/benchmarks/results/2026-11-08_cybertiel-70tps-cpuvision-win.md#L14-L104
[C1]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-common.h#L461-L481
[C2]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-common.cpp#L141-L158
[C3]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_service.py#L47-L61
[C4]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp#L147-L247
[C5]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/src/llama-context.cpp#L507-L519
[C6]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/src/cybertiel_stream_expert_upload.hpp#L19-L48
[C7]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/ggml/src/ggml-backend.cpp#L1115-L1127
[C8]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/common/speculative.cpp#L2961-L3002
[C9]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/common/speculative.cpp#L1489-L1931
[C10]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_service.py#L309-L339
[C11]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/deploy/engine-source.json
[C12]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_registry.py#L80-L95
[C13]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/cybertiel_model.py#L164-L197
[C14]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/cybertiel_model.py#L438-L461
[C15]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/qwen36_allocation_guard.py#L524-L830
[C16]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/guarded_qwen_backend.py#L63-L68
[C17]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/benchmarks/qwen36_performance_screen.py#L93-L250
[C18]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/cybertiel_model.py#L46-L90
[C19]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/guarded_qwen_backend.py#L203-L224
[C20]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/promote_cybertiel.py#L29-L100
[C21]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/start_runtime.py#L15-L20
[C22]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-context.cpp#L4692-L4759
[C23]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/src/llama-context.cpp#L2737-L2868
[C24]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-context.cpp#L4270-L4289
[C25]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_service.py#L253-L270
[C26]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_service.py#L23-L26
[C27]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/benchmarks/cybertiel_domain_candidate.py#L8-L24
[C28]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_registry.py#L137-L172
[C29]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/tooling/wsl-memory/README.md#L9-L50
[C30]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-context.cpp#L4502-L4581
[C31]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-context.cpp#L1845-L1863
[C32]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-task.cpp#L1756-L1915
[C33]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-task.h#L721-L728
[C34]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-context.cpp#L2769-L2781
[C35]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_service.py#L196-L224
[C36]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/model_controller.py#L478-L515
[C37]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/benchmark_service.py#L74-L86
[C38]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/qwen36_allocation_guard.py#L205-L304
[C39]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/guarded_qwen_backend.py#L268-L269
[C40]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/model_controller.py#L542-L548
[C41]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/restore_strata.py#L318-L336
[C42]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/snapshot_deployment.py#L193-L204

[C43]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/cybertiel_model.py#L240-L293
[C44]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/native_workspace_runtime.py#L24-L78
[C45]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/src/llama-context.cpp#L2756-L2777
[C46]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/tools/server/server-context.cpp#L3071-L3086
[C47]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/scripts/runtime/cybertiel_model.py#L1017-L1090

[C48]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/deploy/models.json#L73-L77
[C49]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/deploy/runtime/controller-source.json#L12-L24
[C50]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/deploy/manifest.json#L13-L63

[C51]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/common/speculative.h#L98-L100
[C52]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L13374-L13460
[C53]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp#L387-L404
[C54]: https://github.com/jtmb/veyra-monorepo/blob/ab979bd622c4c92ba487936c6b815df90e988248/libs/strata-workbench/native/llama.cpp/common/arg.cpp#L1716-L1725

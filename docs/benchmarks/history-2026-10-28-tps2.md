# Further Strata TPS optimization

## Qualified installed result

The selected profile enables `--adapt-async 1` and reduces the copied expert tier from
4 to 3.5 GiB to balance actual staging memory. The engine binary, exact IQ1_M model,
Huihui/MTP, 131072 context, int8 KV, automatic prefill and explicit reserve0 are unchanged.

Authenticated installed comparison, six natural answers at 127955 prompt tokens each:

| Request position | Original TPS | Installed TPS |
|---|---:|---:|
| First, full prompt read |49.0|57.0|
| Second |58.4|67.4|
| Third |59.6|73.4|
| Fourth |67.7|77.3|
| Fifth |66.7|82.2|
| Sixth |72.2|78.1|

Whole decode: **61.15 to 71.63 TPS (+17.1%)**; geometric mean of ordered ratios +16.6%.
All six passed the independent600-case/large-endpoint oracle, exact ordered key recall,
natural stop and occupied-context checks. A separate isolated six-request candidate run
also passed all six, at73.48TPS, all positions faster. No highest-repeat-only claim.
Raw receipts: strata-tps2-installed-async-balanced.json and its -vs-control.json companion.

Installed first-token latency100.66s versus101.45s; private16.394 versus16.413GiB;
working set22.547 versus22.496GiB. Broader cache/native runs reached23.457GiB working
set versus23.012GiB in the cache control, with private16.402 versus16.420GiB.
Buffered file pages vary by workload; these are actual observations, not a20.9GiB hard cap.

Other qualified behavior:

- Graph:590independent cases, exact keys, natural741-token output after127917prompt tokens,
  46.8TPS. Its unchanged automatic planner chose2560/ring48 under current host cache;
  firstTTFT146.35s is unpaired and is not claimed as a latency improvement.
- Cache: first-answer counts1of3candidate versus0of3matched original, all failures the
  same clock-sampling bug. The original accepted correction fixture was reused unchanged;
  corrected code passed18000operations at128926prompt +961output tokens, naturally complete.
  Failed first answers remain excluded from correct-code TPS. No verifier assertions changed.
- Actual authenticated native OpenCode: onlycache.py changed;8public tests plus18000
  independent operations passed. Manual diff, saved-session reopen and DB integrity passed.
- Authenticated client disconnect stopped its request at17of4096tokens in the same engine;
  correct retry323 and zero active requests followed. An initial helper expected `cancel`,
  while this controller correctly reports `disconnect` for GeneratorExit. The failed label
  expectation survives; a source-backed review verified the original evidence without replay.
- Existing batch stop/restart, correct generation and unload passed; protected service
  remains ready/unloaded, no model or OpenCode process remains.

Profile SHA256:5CBD76ECD33369CDC89B04FCA2E8EB8830224F297BE1648BC33F6CD1778F14DB.
Recovery: restore-pre-tps2-profile.ps1 with the unchanged267C2331... recovery source.
Final requirement and cleanup audit: strata-tps2-completion-audit.json.

Cleanup removed34301640file bytes from five regenerations of the two native bindings
(518144-byte.node and6342184-byte.dll; exact paths in the receipts indexed by the final audit). Proven empty
compiler scratch and inactive empty OpenCode cache/config/state directories were removed.
Earlier refused/unproven exact trees remain protected. Empty state/hf and state/torch
also remain because the Linux scanner extraction helper failed before deletion; no alternate
removal was attempted. No Linux filesystem recovery or Windows C: recovery is claimed.
Installed runtime/state, source/recovery bytes, unique chats and minimal experiment evidence stay.

## Earlier candidate checkpoint (superseded)

The entries below preserve intermediate observations and hypotheses. Pending language in this
history describes that earlier checkpoint; the qualified installed result above is current.

The early7.1%three-request gain did NOT replicate in the six-request installed check.
Original control:4791tokens/86.2281decode-seconds=55.56TPS. Pin+PCIe installed candidate:
4119tokens/76.433seconds=53.89TPS. All twelve interval outputs passed, but the candidate
was slower overall and was reverted. Working config SHA is again
267C2331E05579751949E89907D33BEBD25901E4D2EA77FB936676267883EDCB.
See strata-tps2-default-restored.json; no new default-speed improvement is claimed.

Pin+PCIe+RAM_ADAPT4 passed only3of6 interval answers and is rejected. Its interrupted
first invocation never produced an experiment config/result/server log and sent no prompt;
the separately named completed attempt is tps2-pin-adapt4-start. Failed answers remain
excluded from correct-coding TPS. Source and runtime do not justify approximate routing.

The refreshed control and CPU pool/singleton/host-placement screens below do not establish
a consistent gain. Native metadata shows17gate/up layers of type18,10of21,
20of22and1of23:47of48are covered by STRATA_CPU_IQ_ALL_EXACT1; the finaltype23layer keeps its old path.
Actual runtime GATE engagement and independent correctness passed; throughput did not improve
consistently. Read source at
the exact engine commit, not a guessed quantization inferred from the GGUF filename.
The expert_source.cpp and generate.cpp reviewed files match engine commit a42cc3d7df70
byte for byte (strata-tps2-exact-source-check.json).

Cleanup exception: the installed test receipt omitted its UTC start field. The creation-time
safety check consequently refused the zero-byte comgr-23016 trees. Their exact paths are
protected in strata-tps2-cleanup-retained.json; no retry or ancestor deletion is permitted.
Future installed receipts now obtain the actual owned engine creation time. Other eligible
outputs continue to be reconciled independently. Temporary extracted native bindings remain
for the final native verification consumer, then must be removed with a receipt.

The historical screening narrative below records intermediate evidence and is superseded
by this checkpoint wherever it suggested that the pin+PCIe candidate was a confirmed gain.

User request: continue improving TPS after the completed 0.1.52 delivery.
Owner: 01a18130-9906-7300-bbbb-c95240186afe. Confirmed active tracked goal.
One physical output root: F:\Lean-AMD, NTFS serial1AF2BC8A. Existing candidate and dependencies reused.
Protected source/model/vector/LM Studio/pagefile/clocks/drivers remain unchanged.
Current user profile stays unchanged until a candidate passes repeated near128K coding,
independent correctness, memory/latency comparison and installed/OpenCode/lifecycle verification.

## Current measurements

Latest screening, 2026-10-28 evening: the refreshed original control passed at
51.8/56.3/66.0 TPS (fresh/second/third), private16.419 GiB and WS23.332 GiB.
Pool72 (51.3/51.9/66.7), exact-singleton AVX2 (49.1/58.6/64.3), host-last
(48.2/58.8/64.9) and host-sibling without host participation (51.2/57.3/61.2)
all passed the independent interval checks, but none establishes a consistent gain.
The exact-singleton runtime gate was positively active; it was not a no-op result.
These observations supersede comparisons against the earlier, slower historical control.

KV32768/cache4900/resident2GiB passed at54.7/66.8/63.4 TPS, WS20.560 GiB,
but private18.185 GiB and only121 MiB free VRAM. This is placement evidence, not an
accepted default: private commit increases by1.77 GiB and GPU headroom is tight.
The next isolated comparison uses KV32768/cache4700/resident0.75GiB, with shared-stream
off and explicit reserve still0. It targets private commit near the original16.42 GiB
while retaining more GPU experts. The load recorded717 MiB free VRAM. The diagnostic
requires at least384 MiB before sending a prompt; that admission check does not reserve
VRAM or change model/context. Resident budget remains below the authorized4GiB ceiling.
Actual measured memory, correctness and full-run timing will decide the result.

That neutral-budget run completed:43.6/60.7/72.9 TPS, all three correct with exact
ordered key recall and natural stops. Whole-run54.72 TPS, WS18.757/private16.402 GiB.
The smaller copied tier keeps memory neutral but hurts fresh throughput relative to the
refreshed51.8 control; warm improvements alone do not justify replacing the original.
Original automatic prefill was retained (planner4864/ring96; freshTTFT106.74s).
All owned children retired and empty compiler scratch was removed in its finally receipt.

Next screen: STRATA_SPEC_COST=1 on the original memory placement. Exact pinned source
installs the existing MTP policy's measured-cost chain rule and keeps normal verification.
This is a policy/timing experiment, not an approximation to expert routing or weights.
Completed at51.5/57.3/62.8 TPS, whole-run57.14 TPS, private16.424 GiB; all checks passed,
but no consistent gain over the refreshed control. Not promoted.
Also reviewed adaptive-copy overlap at the exact engine source: both
STRATA_ADAPT_OVERLAP=1 and STRATA_ADAPT_OVERLAP_RESIDENT=1 are required here. It waits
for each layer's copies before using them, and uses the Windows default host-function
signal (#2188); it is separate from the rejected shared-expert stream. Resident overlap
is opt-in because CPU experts and copies can compete for RAM bandwidth. The bounded
screen will require positive runtime engagement, correctness and actual timing.

Unpinned overlap completed at51.6/60.8/69.8 TPS with all checks passing,
private16.423 GiB. Runtime announced the gate, but its actual overlap counter was0/0/0.
This cannot establish a gain from overlapping copies. Source soft_commit_exchanges()
requires pinned resident/exchange memory for this path; otherwise it falls back to the
normal wait. The follow-up tps2-pinned-overlap pins the same4GiB copy, keeps PCIe share
at its original0.55 and requires actual nonzero overlap before attributing performance.

Pinned overlap did engage: cumulative49/90/140 windows took swaps still landing,
with only0.16ms cumulative per-layer wait. All three interval answers passed at
53.3/59.8/66.5 TPS, WS22.682/private16.416 GiB, freshTTFT100.62s.
The source's intended adaptation wait fell to0.03–0.04ms/window, while adaptation
thread join still cost4.58–5.03ms/window. It is a modest candidate, not a default gain.
A fresh six-request original control and six-request candidate comparison is required;
whole-run59.32 versus the earlier three-request control59.12 is not sufficient evidence.

The six-request comparison is complete. Original:61.1497 pooled TPS; pinned overlap:
62.1201 pooled TPS (+1.59%). Geometric mean of the six ordered rate ratios:1.02479,
with four of six positions faster, but the second position17.0%slower. Both first outputs
were636tokens, and the fresh candidate was4.2%faster. FreshTTFT101.45→100.36s;
private16.413→16.425GiB and WS22.496→22.895GiB (candidate includes native/lifecycle work).
This is not sufficiently consistent to promote. Exact prompts, engine digest, all engine
arguments and three reviewed environment differences are audited by compare_tps2.py;
raw comparison: strata-tps2-pinned-overlap-six-vs-control.json.

Pinned-overlap native task passed8public tests,18,000 independent operations, scoped
manual diff review, saved-session reopening, DB integrity, cancellation/retry/reload and
positive retirement. Native source/test/readme evidence survives; see
strata-tps2-pinned-overlap-native-review.json. Reopening initially failed before server
creation because Python's Windows cp1252 default could not decode the native UTF-8
JSONL. The original bytes/assertions were preserved and explicit UTF-8 decoding fixed
the harness. Reopened session and DB checks then passed; no model prompt was replayed.
The newly re-extracted bindings were removed after the last consumer:6860328 bytes,
strata-tps2-pinned-overlap-six-bindings-cleanup.json. All experiment JIT scratch retired.

The remaining measured adaptation thread join still costs roughly5ms/window. Next
screen tps2-adapt48 changes only the existing maximum swaps per adaptation round from
96to48, on the original unpinned placement. It reduces copy work but may hurt cache
adaptation/hit rate; real timing and correctness will decide, without approximating
routing or changing weights. Default cadence4, decay0.7 and minimum gain1.5 remain.

Adapt48 screening passed55.8/63.1/68.0 TPS, and copy join fell to2.31–2.55ms/window.
The longer confirmation produced57.1/69.5/74.7/76.4/(incorrect61.7)/76.1 TPS.
Request4 returned duplicate subtraction pieces and failed the unchanged normalization
oracle; all original bytes and failed traceback survive. Five of six pass is insufficient:
the complete-run correct-coding aggregate is null and this candidate is rejected.
Private peak16.545 GiB also exceeded the paired original16.413 GiB. Its native task,
18,000 independent operations, cancellation/retry/reload and read-only session reopening
passed, but those do not erase the near-context failure. The real scoped diff only replaces
the premature-expiry loop with a complete expired-key scan; tests/README stayed unchanged.
After reopen, another6860328 bytes of regenerated bindings were removed, receipt
strata-tps2-adapt48-six-bindings-cleanup.json. Its JIT cleanup retained no new exception.

Next: tps2-async-neutral, original96swap batch/cadence4 with --adapt-async1, shared-stream0,
resident3.75GiB. Pinned exact source allows the explicit async path on HIP; only its automatic
self-selection is CUDA-only. It adds96 bounce buffers. The unchanged native layout's largest
blob is2662400 bytes, so additional staging is255590400 bytes (0.238037GiB). Reducing the
copied tier by0.25GiB offsets that known allocation; actual memory and code quality still
decide. Startup positively reports the asynchronous tier; per-request round/swap counters
must confirm real work. No overlap flag or rejected shared-expert stream is combined with it.

Primary research refreshed: pinned docs/DETAILS.md describes async swaps between windows and
explicitly notes non-bit-exact output across runs. Existing exact model/routing/weights and
independent code-quality gates remain mandatory. Issue3978 reports a faster multi-parameter
bundle on two NVIDIA cards, with no correctness gate; its percentage is not evidence for
this Radeon setup. STRATA_EXCHANGE_ROTATE was eliminated without a model run: the exact
source requires a fully mapped/pinned complement and rejects partial complements; our
bounded4GiB copy is partial. Do not enlarge RAM to obtain that flag's reported gain.
https://github.com/Niko1221/Strata/blob/v0.2.7/docs/DETAILS.md
https://github.com/Niko1221/Strata/issues/3978

Async3.75 screening passed53.9/64.3/71.6 TPS, whole-run62.39 TPS, with actual
46/92/141 cumulative async rounds and12763 experts swapped. Adaptation join fell to0,
but private memory was16.645 GiB (WS22.484), above the original16.413 GiB. The single
staging-allocation estimate did not predict the complete measured process footprint;
it is not treated as a memory pass. Its same-setting six-request follow-up was cleanly
cancelled during prefill:0completed outputs,0partial characters, engine reported cancel,
positive unload/owned supervisor exit and no children. Keep the failed/cancelled receipt
and sentinel; it supplies no throughput result and is not a crash or code-quality failure.

tps2-async-balanced-six now uses resident3.5GiB, based on the measured delta, with async1,
original96swap batch/cadence4 and otherwise original settings. All six near-context
outputs and actual memory must pass before spending a new native qualification run or
changing the installed default. No claim is made from the calculated staging estimate alone.

Cleanup this continuation: strata-tps2-bindings-cleanup.json records removal of
state/tmp/.bun-403585890-3cba9b8dc4fa4e45.node (518144 bytes) and
state/tmp/.bun-403585890-ec0fa178f1aa34c.dll (6342184 bytes), total6860328 bytes.
Native consumers exited; installed executable, generated code and chat/reopen evidence survive.
strata-tps2-restoration-temp-cleanup.json records removal of three comgr15432 trees and
their output directories (0file bytes), using the preserved PID/creation-time/unload proof.
Six empty comgr12124/14032 trees lack exact startup PID/creation-time proof and remain
protected, with exact paths in strata-tps2-restoration-unproven-temp.json. The five
comgr23016 trees and original comgr24020 refusal also remain protected. No alternate
deletion was attempted. Experiment-owned scratch is independently reconciled after each run.

The summary now includes unique engine request IDs, raw decode milliseconds and a
whole-run tokens/seconds aggregate only when every request passes independent checks,
ordered key recall, natural completion and non-reasoning coding eligibility. Partial
quality passes cannot produce an apparently successful full-run aggregate.

The same frozen interval recipe and three original context keys are reused. Actual input is
127955 tokens, with complete natural outputs. Refresh: tps2-baseline measured42.9fresh/46.2warmtps,
104.89s/0.36sTTFT; both outputs passed600random cases and the large-endpoint oracle. Historical
45.8/56.4tps is not substituted for today's matched control. Summary: evidence/strata-tps2-summary.json.

Completed screening (all actual127955prompt tokens, natural stop, independent600-case pass and3/3keys):

| Setting | Fresh / warm decode TPS | Peak engine WS / private GiB | Initial decision |
|---|---|---|---|
| Accepted baseline |42.9 /46.2|19.63 /16.42|Current control |
| Pin existing4GiB |40.4 /54.7|18.89 /16.42|Mixed; fresh regresses, no promotion |
| Spec6, minimum confidence0.3 |48.1 /44.9|18.87 /16.42|Mixed; warm regresses, no promotion |
| Expert-cache4300 |49.9 /55.6|19.27 /16.91|Both faster; +0.49GiB private cost disclosed, repeat/cross-workload confirmation required |

Shared-expert fork (`STRATA_SH_STREAM=1`, KV resident0) is rejected. It stalled in the
first decode window, with the host at layer step1 and workers parked. The engine watchdog
captured strata/strata-stall-15824.dmp then exited1. Finally unload found no engine children
and stopped the owned diagnostic service. Preserve the exact log, failed receipt and unique
dump; do not replay this spent diagnostic or infer a hardware/driver cause. Working profile
never enabled the flag. Subsequent experiments explicitly keep the shared fork off.

RAM_ADAPT1 engaged (179 experts promoted in the fresh request,347 cumulative after the warm one).
It passed at43.9/51.4tps, private16.41GiB, WS18.63GiB. The automatic planner changed6144→2560
and ring96→48, inflating freshTTFT to144.35s; no latency attribution to RAM adaptation is made.
Next comparisons fix prefill6144/ring96, the shape of the original matched control.

Pinned4GiB with PCIe share1.0 passed three natural interval outputs at45.5/53.3/61.7tps,
freshTTFT101.41s, warm0.31/0.17s, WS19.33/private16.41GiB. Actual PCIe share was4.1–5.3%
of routed experts. Third warm output is not compared with the control's second output;
a matching three-request fixed-shape baseline is running before any promotion claim.

That baseline passed at47.0/42.2/55.2tps (fresh/second/third), WS20.36/private16.42GiB.
Across the whole recorded three-request decode, baseline2081tokens/42.9641s=48.44tps;
pin+PCIe2112tokens/40.7225s=51.86tps, about7.1%higher. Fresh45.5against47.0is within
the earlier fresh42.9–47.0spread; it is not claimed universally faster. No highest-repeat-only claim.
Workers8 passed quality but fell to38.3/44.6tps and is rejected. Default11 retained.
The candidate now needs graph/native-tool/lifecycle confirmation before promotion.

Graph screening: fixed-shape baseline and pin+PCIe each passed1of3 first answers; all failures
were the source vertex's initial distance and remain excluded from correct-coding TPS. Generic
and then a tiny public-contract counterexample did not repair the fast fixed-shape answer.
No private random graph or expected verifier implementation was given to the model. Candidate
with original automatic prefill passed2of3, at49.8 and61.1tps; first answer failed. Consequently
fixed prefill/ring will NOT be promoted. Keep the original automatic prefill policy.

Native OpenCode candidate passed8public tests,18,000 independent operations, scoped diff review,
native saved-session process reopening and database integrity. Candidate cancellation/retry,
reload/unload and supervisor retirement passed. See strata-tps2-native-candidate-review.json
and strata-opencode-tps2-graph-pinpcie-reopen.json. A final thinking-low graph repair is being
checked as a quality fallback, excluded from coding-speed comparisons. Next: six-request
original-policy control and six-request installed candidate confirmation; promote only a real gain.

Thinking-low correction passed all590graph cases with exact ordered key retrieval, naturally
stopping after939total generated tokens at128864actual prompt tokens (129803total). Reasoning
and answer are recorded separately. This is quality fallback evidence, excluded from coding-TPS
comparisons. Fast mode and original automatic prefill remain the user defaults. Minimal
pre-extension config recovery source: strata/recovery/strata-coder-uncensored.pre-tps2.json.

## Experiments and source rationale

| Candidate | Mechanism | Evidence/decision |
|---|---|---|
| Bounded pin4 | Pin the existing4GiB resident copy and allow existing PCIe share0.55; avoid increasing expert bytes | Testing; CPU expert time was23–36ms/window in the previous accepted run, GPU reach16–17ms. Must demonstrate actual PCIe engagement and independent code quality. |
| MTP depth/confidence | More accepted tokens per expensive verifier window | Next after pin result. Measure output tokens over full decode, draft acceptance and natural completion; do not compare speculative offers. |
| KV/expert-cache split | Host-stream part of KV to free expert VRAM | Candidate only if memory cost fits accepted footprint. Exact model/context/KV precision retained. |
| Shared-expert overlap | Use CPU wait to hide GPU shared-expert work | HIP defaults off because Windows event dependencies can cost more. Test only without KV streaming; upstream warns about that combination on Windows. |
| RAM adaptation | Replace cold entries within existing4GiB copy | Exact routing/weights retained, may reduce repeated file reads; read/copy overhead must pay. |

Sources inspected2026-10-28: pinned release docs/AMD_HIP.md and docs/DETAILS.md at
https://github.com/Niko1221/Strata/tree/v0.2.7 ; current relevant C++ files saved with exact
source paths under research/upstream-0152-*. The runtime logs decide actual engagement because
source tag and release bundle can differ. Shared-stream issue:
https://github.com/Niko1221/Strata/issues/816 . HIP host-memory semantics:
https://rocm.docs.amd.com/projects/HIP/en/latest/how-to/hip_runtime_api/memory_management/host_memory.html .

Latest release metadata now labels v0.2.7 as0.2.7.1 and also offers control0.1.53, while the
RDNA3 engine remains0.1.52 with its identical recorded digest. No unrelated control upgrade
is promoted as a decode improvement. Full metadata: evidence/strata-tps2-upstream-release.json.

Each experiment.py invocation uses isolated localhost18082, refuses existing engine/port
ownership, records actual tokens/timings/memory, and unloads/stops in finally. Empty compiler
scratch created by the exact observed engine PID is reconciled by reconcile-tps2-temp.ps1;
nonempty/active/refused targets remain protected. Source/config/output/logs are retained as
minimal reproducibility and unique experiment evidence. No new compiler/dependency tree is built.

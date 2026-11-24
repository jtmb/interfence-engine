# Ornith Q8 reduced draft head:130.06 raw TPS, no complete answer

## Decision

**Reject this pilot as120TPS qualification.** Native generation reached130.06TPS,
but all8192 tokens were reasoning; final answer was empty and finish was`length`.
No controls were spent, no speed/default setting was promoted, and no unchanged
replay is allowed. Best independently correct unpaired observation remains85.46TPS.

The unbudgeted chunked case is the eighteenth retired speed pilot, distinct from
the guard-stopped timestamp diagnostic and two custom-runtime load failures below.
The4096/6144-budget cases are pilots19/20; both failed independent correctness.
The owner's subsequent explicit"ok try now" authorized one fresh6144 retry
(pilot21). It reached140.70 raw TPS but reproduced the exact same wrong final
code **and reasoning bytes**. This is an owner-requested retry, not an autonomous
replay, accepted speed improvement or a discarded failure.

## Mechanism and preserved settings

Partial profiling motivated upstream [PR31031](https://github.com/ggml-org/llama.cpp/pull/31031):
copy selected Q8 output-head rows for **draft proposals only**. Target weights,
full248320-token target vocabulary,131072 context, target/draft Q8 caches, thinking,
sampling/seed42 and8192 total cap remain unchanged. All user workloads stayed
running. No CPU-offload/thread/affinity, driver, clock or resource-policy changes.

The65536-ID list was frozen from independent allowlisted Python stdlib files,
never frozen prompts/answers/oracles.99.4020% held-out stdlib coverage does not prove
coverage of model reasoning or multilingual code. The unmerged patch can reduce
draft acceptance outside that list; every proposal still requires target verification.

## Distinct retained attempts

| Attempt | Observed result | Decision |
| --- | --- | --- |
|`220845 ... b12177-vsub ... ae8132`| Preflight rejected GPU identity; no inference/guard report. Windows loaded the Vulkan DLL, but GGML dynamic discovery required its missing`ggml_backend_init` export.| Preserve; diagnosed linked-backend/plugin mismatch, not a reason to weaken matching. |
|`222122 ... b12177-vsub-linked ... ecfe10`| Explicit linking fixed device discovery; load then stopped at313.09MiB shared-GPU growth, above the unchanged256MiB hard limit. No inference/subset-copy completion.| Engine/telemetry retired; no action started. Preserve; no unchanged replay. |
|`222715 ... b12177-vsub-chunked ... 36c8b5`| Readback/upload limited to8MiB chunks; load passed; native head/GPU sampler evidence present;130.06 raw TPS but truncated8192-token reasoning-only response.| Clean guard and full retirement, failed completion/correctness. No matched aggregate. |
|`223659 ... b12177-vsub-budget ... c65a1a`| Pinned PR25919 compatibility build,4096 positive thinking budget: natural4328-token answer at127.19 raw TPS, but subtraction failed the unchanged oracle.| Clean guard/full retirement; reject; no controls/promotion. |
|`223916 ... b12177-vsub-budget ... dd95a8`| Same compatibility build,6144 positive budget: natural6383-token answer at128.19 raw TPS, but invalid/reversed subtraction pieces failed normalization.| Clean guard/full retirement; reject; no controls/promotion. |
|`232801 ... b12177-vsub-budget ... 093ea4`| Owner-requested fresh6144 retry:140.70 raw TPS, same6383-token output and byte-identical reasoning/final code, same normalization failure.| Clean guard/full retirement; reject, no matched controls/promotion. |
|`233108 ... b12177-vsub-budget ... b50e35`| New full-draft-vocabulary candidate on the same binary:121.75 raw TPS, natural6393-token answer, subtraction failed frozen random case33.| Clean guard/full retirement; reject. Pruning is not the sole cause; no matched controls/promotion. |
|`233459 ... b12177-vsub-budget ... 3840a7`| Reduced draft head with CPU target sampler:130.76 raw TPS, natural6383-token answer, identical reasoning/final code and normalization failure to the GPU-sampler retry.| Clean guard/full retirement; reject. Target GPU token selection is not the sole cause. |

Only`ggml.dll` changed in the explicit-link repair. The subsequent stored-row copy
loop bounds both transfer directions without converting/requantizing rows. Enlarged
synthetic CPU full-vs-subset/EOG/fallback tests cross chunk boundaries and pass;
those tests are F32 synthetic evidence, not broad Q8-model or native-tool acceptance.

## Chunked pilot evidence

| Dimension | Observation |
| --- | --- |
| Configuration | MTP3, greedy proposals, stochastic target0.6/top-k20/top-p0.95, target u128, draft u32 |
| Native copied head |65536 of248320 IDs, one copied LM head, no fallback warning |
| Native target sampling | Backend sampler initialized, no disabling warning |
| Actual prompt/output |182 /8192 tokens |
| Raw reasoning-inclusive rate |130.0597TPS;8191 measured decode tokens /62.978787s |
| Finish / final text |`length` /0 characters |
| Fresh load / TTFT / request wall |8.375s /1.219s /64.204s |
| Draft acceptance |5488 of8108 proposed tokens (67.69%) |
| Peak shared growth |92.645MiB over baseline, no guard stop |
| Minimum host RAM / commit headroom |12.47 /12.54GiB |
| Peak dedicated GPU |15.00GiB, global adapter measurement |
| Lifecycle | Engine/action/telemetry workers retired; authenticated idle/unloaded; no backend process/listener |
| Public discovery | Seven owned/native profiles; public map/default unchanged |

This is not correct-code throughput, an end-to-end tool result, repeatability,
matched speed improvement, occupied128K or universal model-quality evidence.
No model/profile/evidence files were deleted; all rejected bundles remain side by
side. The original fixture/oracle and previous failures are unchanged.

## Positive thinking-budget compatibility and remaining quality failure

[PR25919](https://github.com/ggml-org/llama.cpp/pull/25919) exposes reasoning-end
forced tokens to the backend-selected-token path. The corrected one-commit pinned
delta applies cleanly; upstream native reasoning-budget tests and a separate
forced-token/clone/reset CPU test passed. These do not by themselves prove native
combined GPU/MTP correctness. See the research record for the initial diverged-base
preparation refusal, preserved before any source edit, and the corrected pins.

The4096-budget pilot retained GPU sampling and confirmed the subset head. It
completed naturally at127.1860TPS,4328 output tokens,35.281s request wall,1.250s
TTFT and8.641s fresh load, with2838/4467 accepted draft tokens. The final code
failed subtraction on the first frozen random case. Inspection found incorrect
overlap conditions and independently subtracting every cut from the original base
instead of carrying the surviving pieces. The reasoning cutoff occurred during
its own boundary review; no fixed oracle or solution was injected afterward.
Native forced-override DEBUG lines were not printed at the selected verbosity;
the recorded count0 means unobserved, not proof that the budget was ignored.

The distinct6144-budget screen also failed: natural6383-token answer at128.1912
raw TPS,50.000s request wall,0.203s TTFT and4206/6528 accepted draft tokens.
Its subtraction produced a reversed piece`(-24,-27)` and retained incorrect
cut-accumulation logic. Both budgets stay inside the8192 total cap; no output
extension, changed seed or oracle weakening was attempted. Further blind budget
or depth sweeps are not justified by these results.

Full/reduced heads use the same binary/budget/sampling in any future declared
matched comparison, but **none has been run** because neither pilot passed.
Both original arm/measurement/oracle files remain unchanged. Final reconciliation
verified all16 deployed source hashes, model/dependency/vocabulary/profile pins,
seven advertised profiles, unchanged public map/default,45 private entries,
idle/unloaded controller and no backend listener/process. All workers retired.

The next unresolved question is GPU numerical/model-quality behavior, not whether
the raw decoder can exceed120TPS. Upstream batch-variance reports remain hypotheses
for this host; do not turn them into a diagnosed cause or replay spent failures.

## Owner retry and next accuracy-directed candidate

After the owner explicitly requested a retry, admission reverified the16 deployed
hashes, native bundle/model/list/profile pins, seven advertised profiles and
idle/unloaded/no backend process/listener. The fresh run finished naturally in
45.562s,0.203s TTFT,6383 tokens,4206/6528 accepted draft tokens at140.6967 raw TPS.
Its reasoning/final output match the earlier6144 failure byte for byte. All guard
and worker-retirement checks passed; it is still not an independently correct
120TPS result. The owner did not authorize this agent to stop any workloads, and
none was stopped to obtain this observation.

A new candidate-only full-draft-head screen is declared: same exact GPU-budget
binary,6144 positive thinking budget, prompt/oracle/sampling/seed/cap/context/Q8
caches, removing only`--spec-draft-vocab`. This tests whether vocabulary pruning
contributes to the coding failure, not another seed/budget/depth sweep. It is an
accuracy candidate, not a matched qualification control spent after a failed pilot.
The existing private full-head profile is used; no catalog/default/source change.
The full-head candidate finished naturally at121.7456 raw TPS/6393 tokens,
52.719s request wall,0.219s TTFT and4205/6564 accepted draft tokens. The frozen
subtraction oracle failed at case33. Final-code inspection found that an entirely
internal cut incorrectly deleted the whole base interval; reasoning explicitly
endorsed that same wrong rule. Native GPU sampling was confirmed, no subset was
initialized, and every guard/worker-retirement check passed. Removing pruning
therefore did not close the correctness gate. This is retired speed pilot22.

### Target-sampler isolation, not CPU model tuning

The next accuracy candidate retains the reduced GPU draft head and exact binary,
switching only target token selection back to the original CPU sampler (removing
`--backend-sampling`). No model layer, cache, thread, affinity or workload moves.
It retains the same nominal sampling parameters/seed42,6144 positive thinking
budget and8192 total cap. CPU and GPU samplers need not share an identical random
stream; a different answer alone would not prove a GPU implementation bug.

Two private full/reduced-head CPU-sampler profiles are staged for an honest
same-sampler comparison if the candidate passes correctness and120TPS. Current
16-file source deployment is
`D:\Codex\strata\runtime\ornith9b-draft-vocab-cpu-sampling-2026-11-09`;
only`agentic9b_runtime.py` changed.47 focused CPU checks passed, public map/default
and seven advertised profiles are unchanged;47 private benchmark entries.
The reduced-head/CPU-sampler case finished naturally at130.7607 raw TPS/6383
tokens,48.984s request wall,0.187s TTFT and4206/6528 accepted draft tokens. No
target backend sampler was initialized; the reduced GPU head was confirmed.
Its final code **and reasoning** match the GPU-sampler retry byte for byte, with
the same normalization failure. All guards/workers retired cleanly. This is
retired speed pilot23. Neither pruning nor target GPU token selection alone
explains the observed incorrect answers.

### No-speculation reference: resource-stopped, no correctness conclusion

A separate one-request diagnostic disabled speculation and pruning, retaining
the same pinned binary/full Q8 target/CPU sampler,131072/Q8 caches,6144 positive
thinking budget,8192 cap, fixed prompt/oracle/sampling/seed. It was explicitly
excluded from speed qualification; no public setting changed. The source profile
check initially rejected the no-draft default, before staging/deployment; that
CPU fixture failure was corrected and retained in the preparation receipt.

`2026-11-09_234326_ornith9b-no-spec-quality-reference-5facae` stopped after2159
tokens on the unchanged sustained-shared-GPU-growth guard. There is no final
answer, no natural finish and no independent correctness verdict. Its44.82 raw
partial rate cannot establish a no-MTP baseline or any speed conclusion. The
engine/action/telemetry workers positively retired; the original stop remains
visible and no unchanged retry was attempted.

Final read-only verification confirmed idle/unloaded, no19082 listener/model
process, all16 deployed source hashes, unchanged public map/default and seven
advertised profiles.48 private entries remain. Current source deployment:
`D:\Codex\strata\runtime\ornith9b-no-spec-reference-2026-11-09`.
The diagnostic reference is separate from23 retired speed pilots, the earlier
timestamp diagnostic and two custom load failures. No matched controls/promotion.
CPU checks:168 passed/one deliberate ownership skip (169 scheduled); repository
checks102 Python files,20 skills,22 PowerShell files passed.

## Private evidence

All three full run names live below
`D:\Codex\strata\benchmarks\2026-11-09\`, unchanged. Preparation/build/diagnosis
receipts live under`model-setup\2026-11-09-agentic9b\draft-vocab-*`.
The chunked arm SHA-256 is
`9024c8a73e35fc4244133ba1b8fa7ba852d81b4c84f1505a36cb053bd1d89dfe`;
the independent post-retirement receipt is`draft-vocab-chunked-v1/pilot-analysis.json`.
The two budget trials' final receipt is
`draft-vocab-gpu-budget-v1/pilots-final-reconciliation.json`.
Explicit retry authority/logs are preserved in
`2026-11-09_232800_owner-requested-retry/receipt.json` under the same task root.
The later isolation and diagnostic retirements are recorded in
`draft-vocab-cpu-sampling-v1/isolation-final-reconciliation.json` and
`draft-vocab-no-spec-reference-v1/final-inspection.json`.
See [the primary-source research record](../../research/2026-11-09-ornith9b-rdna3-120tps.md)
for pins, source changes and known limitations.

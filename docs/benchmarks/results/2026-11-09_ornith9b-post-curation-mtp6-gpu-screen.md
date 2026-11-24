# Ornith9B: post-curation MTP6 GPU screen

## Decision

**Reject; no faster usable configuration was qualified.** The one new pilot
produced83.02 raw reasoning-inclusive TPS but exhausted the unchanged8192-token
cap with no final answer or code. Correct-code throughput is unavailable.
No matched control requests or unchanged replay were spent, and no profile/default
was promoted. Best correct standalone observation remains85.46TPS, unpaired;
repeatable100+/120TPS and strict native OpenCode acceptance remain open.

## Candidate and preserved settings

The owner requested further GPU-side optimization after fixing the model-picker
clutter. The [45-to-seven curation](../../operations/2026-11-09-model-picker-curation.md)
was completed and verified before this trial. An already-staged private profile
was used, creating no additional picker choices, profiles or model downloads.

The candidate changed MTP depth3→6 relative to the prior probabilistic GPU/u128
pilot. More speculative verification can amortize target Q8 bandwidth, but any
benefit depends on acceptance and draft cost; that mechanism was a hypothesis,
not a speed result. It used the existing exact MSVC b12177 native subset, automatic
GPU kernels and ubatch128. It did not repeat the rejected tiled-MMQ override or
the previous u256 shared-growth configuration.

The same Ornith Q8_0 weights,131072 configured context, target/draft Q8_0 caches,
thinking, temperature0.6/top_k20/top_p0.95/seed42, frozen prompt/verifier and8192
total output cap were preserved. No separate positive reasoning budget was sent,
avoiding the known native GPU-sampler fallback. CPU placement/threads/affinity,
apps, clocks, drivers and every resource guard were unchanged.

## Observation

Toronto start:2026-11-09 20:41:25. One request;182 occupied input tokens, not128K.

| Measurement | Observation |
| --- | ---: |
| Native raw reasoning-inclusive decode |83.0200 tokens/s |
| Generated tokens / native decode time |8192 /98,662.958ms |
| Request wall time |98.875s |
| Load-to-ready |3.422s |
| First-token latency |0.203s |
| Native prefill |1048.62 tokens/s |
| Draft proposed / accepted |13,943 /5,867 (42.08%) |
| Completion |Length limit; reasoning only, no final code |
| Minimum available host RAM / commit headroom |17.838 /22.597GiB |
| Sampled peak dedicated / shared GPU memory |13.415 /0.586GiB |

Native sampler initialization was present and no backend-sampling disable warning
appeared. MTP acceptance was positive. Those facts establish effective native
paths, not independent correctness. Lower acceptance is consistent with increased
draft waste, but this unpaired pilot is not a controlled causal kernel profile or
a benchmark improvement/regression estimate. All user workloads stayed running.

## Lifecycle, library and evidence

The engine, action worker and telemetry worker positively retired with clean
resource checks. A subsequent authenticated snapshot confirmed connected,
idle/unloaded, zero in-flight requests and no backend19082 listener. The catalog
hash was unchanged; live and offline discovery still agree on seven public
profiles with one Ornith, plus38 unadvertised benchmark entries. All16 deployed
source hashes match the curation descriptor. No controller restart was needed.

Current deployment remains
`D:\Codex\strata\runtime\catalog-curation-2026-11-09`. Private run evidence is in
`D:\Codex\strata\benchmarks\2026-11-09\2026-11-09_204125_ornith9b-q8-mtp6-gpu-sampling-b12177-msvc-above100tps-ffa67d`.
Its declaration, native request identity, raw outputs/timings, guard report and
retirement witnesses remain intact. The separate
`model-setup\2026-11-09-agentic9b\post-curation-gpu-mtp6-ledger.json` records final
verification and the preserved prior ledger hash. There are now17 retired pilots;
earlier ledgers and all protected cleanup targets were left unchanged.

Only documentation changed after this experiment. CPU source/policy verification
remains147 passed with one deliberate ownership skip (148 scheduled), not a new
real-model quality claim. Repository checks passed96 Python files,20 skills and
22 PowerShell files. No commit, push or publication occurred.

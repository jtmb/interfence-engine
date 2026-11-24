# Selected Ornith9B —100TPS target

**Observed outcome:** acquisition, controller staging and nine guarded pilots are
complete;100+TPS and strict native formatting are not qualified. Best correct
unpaired pilot85.46TPS; faster106.18TPS failed correctness. See the
[full results and remaining gates](../benchmarks/results/2026-11-09_ornith9b-q8-speed-screen.md).
The preparation description below is retained as historical scope, not current
download/acceptance status.

The owner selected **Ornith-1.5-9B**, requested removal of the other9B models,
and set a target of **at least100 generated tokens/sec** on the AMD Radeon
RX7900XT (20GiB). This replaces the pending three-model comparison as the next
priority. Selection is the owner's decision, not a locally measured benchmark win.

The subsequent instruction is to **push higher than100TPS without further model
quantization**.100TPS remains the floor, not a ceiling. No higher rate has been
measured at this checkpoint.

## Preserved contract

- Pinned Ornith Q8_0 weights in our independent `F:\Strata-data\models` library.
- Context131072; target and draft K/V Q8_0; thinking enabled; temperature0.6.
- Existing engine stays pinned. Its help confirms `draft-mtp`, probabilistic
  speculative sampling and Q8 draft-cache options; that is not native MTP proof.
- Original and larger-model settings, LM Studio originals, credentials and active
  work remain untouched. No drivers, clocks, pagefile or guard reduction.
- Interactive physical-RAM policy stays200,000,000 bytes; bounded performance
  profiles use the existing strict benchmark policy, never the interactive floor.

## Observed state at preparation

The exact owned all-model acquisition process was positively retired to prevent
the now-unneeded Qwopus download. Ornith's owned5,171,576,832-byte partial was
retained and resumed with `--model ornith`; Qwopus had not started. Full completion
and SHA-256 verification are still pending at this checkpoint.

Our library's other complete9B asset is the9,786,060,096-byte Empero Q8 copy.
Keep it usable until Ornith passes real native acceptance, then remove its owned
weight and native aliases with exact inactivity checks and a deletion receipt.
Keep the historical control profile and acquisition/isolation evidence. Dormant
LM Studio registrations/original files and all27B/35B/Coder assets are separate.

## Qualification and tuning

`agentic9b_setup.py stage --model ornith` prepares Ornith-only no-draft, MTP2/3/4/6,
MTP2/3 GPU-sampling candidates and a separate200MB interactive profile referencing
the same single asset. The GPU-sampler flag is experimental and its effective
behavior/performance remains unverified until native execution.
Stage/activation does not load a model. MTP variants additionally require full
artifact metadata proving the integrated NextN tensors; a prefix inspection or
filename is insufficient. Interactive registration is not a speed promotion.

`agentic9b_screen.py --run --model ornith --interactive` checks actual OpenCode
reads, edits, intentional test failure/recovery, independent correctness, selected
wire identity and clean owned retirement. Its native fixture disables real goal
and MCP startup and mocks goal RPC. It makes no TPS claim.

`ornith9b_performance.py` defaults to a no-load predeclaration. Explicit `--run`
uses the shared controller, existing frozen coding oracle and native timings.
A candidate pilot must be correct, naturally complete, positively accept real
MTP drafts and reach100TPS before spending controls. The fresh matched A/B/B/A
comparison uses two answers per arm. It requires unique request IDs, matching
token counters and request settings, all correctness/retirement gates, at least5%
pooled/paired gain and every candidate position at least100TPS. Keep failures;
do not replay a stopped configuration unchanged or count a peak/truncation.
`--control-mtp` and `--control-backend-sampling` allow comparing the next candidate
against the best already-qualified incumbent, rather than repeatedly beating only
the no-draft baseline. `--pilot-only` is a screen, never an accepted speed upgrade.

Rates are reasoning-inclusive **engine decode**, not final-code-only throughput
or end-to-end tool-workflow speed. These are short-input screens: configured128K
capacity is not occupied-near128K acceptance. No automatic profile/default
promotion or claim that100TPS has been met is authorized by source tests.

Private setup/selection evidence is under
`D:\Codex\strata\model-setup\2026-11-09-agentic9b`; future raw benchmarks belong
under `D:\Codex\strata\benchmarks\2026-11-09`. The earlier
[template/harness preparation](2026-11-09-agentic9b-comparison.md) and cleanup
exception remain preserved.

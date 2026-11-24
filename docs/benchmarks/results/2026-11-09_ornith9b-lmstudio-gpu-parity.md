# Ornith9B: LM Studio parity and a real GPU-sampler fallback

## Decision

**The reported120TPS is not reproduced or qualified.** The investigation did
identify an agent-introduced configuration problem: setting a separate positive
reasoning budget causes llama.cpp to disable target GPU sampling, even when
`--backend-sampling` is present. Eight earlier GPU-flag pilots have the native
disable warning. Their historical records are preserved; a requested flag was
not proof of effective target-GPU execution.

Removing that budget produced108.44 raw TPS on exactly the same4,514 generated
tokens, content and reasoning as the87.19TPS budgeted MSVC run. Thinking stayed
enabled and the total output cap stayed8192. **Both answers failed the coding
oracle.** This is one unpaired comparison under changing normal GPU workloads,
not a repeatably qualified24.4% upgrade or correct-code throughput.

All seven follow-up pilots were rejected. Together with the
[initial nine pilots](2026-11-09_ornith9b-q8-speed-screen.md), the best correct
standalone observation remains85.46TPS, without matched acceptance. No default,
ordinary client alias or other9B retirement was promoted.

## What changed, and what did not

Read-only inspection found LM Studio selects Vulkan2.71.0, upstream b12177/
`6c01da627`, built with MSVC19.44. The original owned engine was b11988/
`abb76ab38`, built with Clang20.1.8. Upstream changes include RDNA3 small-n and
large-tile split-K selection, ReBAR detection and recurrent-state graph changes.
Those mechanisms justified investigation, not an assumed speed gain.

The official b12177 Windows Vulkan package was independently downloaded from
ggml-org's release and SHA-256 verified
(`84f0a856431ba9c97eb73a03601f68ce3d509d0eda010ca30a71d3243124ac32`).
It was staged side-by-side, not selected as a global engine update.

To test the exact binary rather than infer equivalence from a version number,
the existing LM Studio standalone server and its12 required native dependencies
were independently copied to the owned D: runtime. Every source/copy hash matched;
the13-file subset is56,827,232 bytes, manifest SHA-256
`b45cdea39d0d5514b51ace553ca4fb4662f81fec4dfc82c7d38354d9678b547a`.
No LM Studio app, Node bindings, SDK, service, settings, credentials, models or
conversation state was copied or changed. This is an owned standalone llama.cpp
clone, not a route through LM Studio. Exact MSVC/Clang build parity alone did not
explain the discrepancy.

Every candidate retained the original Ornith Q8_0 artifact, configured context
131072, target/draft K/V Q8_0, temperature0.6/top_k20/top_p0.95/seed42 and thinking
enabled. No CPU layer/expert offload, thread/affinity optimization, driver/clock
change or user-workload pause was applied. Greedy **draft proposals** still use
the target's temperature0.6 sampler and native sample-and-match verification;
they are not greedy target generation or thinking-off.

## All follow-up pilots

Toronto start times,2026-11-09. All used the unchanged182-token frozen interval
task/oracle and8192 total output cap, with no occupied128K or broad-quality claim.

| Start | Engine | MTP / draft proposals | Target sampler | Ubatch / kernel | Raw TPS | Outcome |
| --- | --- | --- | --- | --- | ---: | --- |
|18:33:52|Official b12177|6 / probabilistic|CPU; budget4096|256 / auto|65.11|Complete, wrong subtraction|
|18:40:39|Official b12177|3 / greedy|GPU requested, disabled by budget6144|256 / auto|85.51|Complete, wrong subtraction|
|18:46:34|Exact MSVC b12177|3 / greedy|GPU requested, disabled by budget6144|256 / auto|87.19|Complete, wrong subtraction|
|19:00:03|Exact MSVC b12177|3 / greedy|Native initialized, no disable warning; no separate budget|256 / auto|108.44|Complete, same incorrect answer|
|19:01:59|Exact MSVC b12177|6 / greedy|Native initialized; no separate budget|256 / auto|Unavailable|Shared-GPU-growth guard before meaningful output|
|19:06:36|Exact MSVC b12177|6 / greedy|Native initialized; no separate budget|128 / tiled MMQ|65.58|Complete, incorrect; reject kernel path|
|19:11:34|Exact MSVC b12177|3 / probabilistic|Native initialized; no separate budget|128 / auto|95.05|Output cap; no eligible complete result|

Tiled MMQ was a GPU-side dispatch experiment using the source-confirmed,
process-scoped`GGML_VK_DISABLE_MMVQ=1`. It did not alter model/cache precision.
Ubatch128 reduced the physical workspace after the preserved shared-growth stop;
logical batch/context and CPU placement were unchanged. It completed safely but
did not earn a performance or quality promotion. No stopped case was replayed
unchanged and no matched controls were spent.

## Workload and safety boundary

With the model unloaded and zero controller requests, read-only ADL samples
reported69–70% graphics activity. Three Windows per-process GPU-counter samples
confirmed concurrent rendering/video work. Utilization from separate engines
must not be added together, and this is not proof that contention explains the
entire speed gap. It invalidates any claim that these were idle-GPU measurements.

The owner explicitly required **keeping all workloads running and optimizing
only the GPU path**. That requirement was followed. No app/process was paused,
closed, reprioritized or reconfigured, and no further isolation permission is
being assumed. The short MTP6 ADL trace recorded up to2932MHz core and64C hotspot;
eight samples do not establish a sustained thermal/clock diagnosis.

Every started engine and action/telemetry worker positively retired, including
the shared-growth stop. Its original witness and archived admission remain.
The resource guard,1GiB GPU reserve and owner200,000,000-byte interactive physical
RAM cutoff were not weakened. The final controller was connected, idle/unloaded.

## Durable fixes and remaining gate

The harness now rejects the known positive-budget/GPU-sampler combination before
any runtime action, and checks native sampler initialization/disable messages
instead of accepting the CLI flag as evidence. Scoped GPU-kernel overrides and
newer-engine executable/dependency identities are strictly verified; other model
families retain their original pinned executable.

The final expanded aggregate CPU suite passed144 tests with one deliberate
ownership skip (145 scheduled), including fail-fast sampler admission. Repository
checks passed95 Python files,20 skills and22 PowerShell files.
These source checks do not establish model quality or120TPS. No new native
OpenCode workflow was spent in this follow-up; the earlier exact-formatting and
client-rollout gates remain open.

Private evidence is indexed by`lmstudio-parity-ledger.json` under the existing
`D:\Codex\strata\model-setup\2026-11-09-agentic9b` root. The original nine-pilot
ledger, all16 run directories, sampler warnings, failed answers, raw timing,
retirement proofs and protected cleanup exceptions remain intact. The current
16-file controller source is
`D:\Codex\strata\runtime\ornith9b-msvc-gpu-sampling-2026-11-09`.

The confirmed sampler fallback has been corrected in the experimental path;
**a complete, independently correct, repeatable100+/120TPS result is still open**.

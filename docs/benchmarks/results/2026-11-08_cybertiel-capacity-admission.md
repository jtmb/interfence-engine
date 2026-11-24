# Capacity-scoped admission implementation and one code/vision screen

Date: 2026-11-08, 00:29–00:34 America/Toronto.

**Admission implemented and verified. One newly admitted screen passed coding,
but failed the unchanged visual assertion. No promotion or gameplay.**

## Candidate-only guard extension

`qwen36_allocation_guard.run_guard(..., capacity_candidate=...)` accepts only
`cpu24-v2-capacity18-commit29-v1` on the reviewed CPU24/no-op-offload/ubatch128
private screen. Wrong candidate/placement or disabled startup/GPU/shared guards
are rejected before telemetry or process creation. The callback bound remains180s.

The additional checks require **available physical RAM>=18GiB and commit
headroom>=29GiB**, both initially and after suspended process attachment, before
resume. They reuse the existing native telemetry validation: missing, invalid or
stale data fails closed. Pre-resume requires a sample acquired after suspended
setup; an old queued sample cannot grant admission. Each check records its phase,
sample/check timestamps, observed capacity and outcome.

Initial refusal creates no model process. Pre-resume refusal retires the exact
suspended owned Job without resuming it. There is no load/retry/wait-for-capacity
loop. The collector's ordinary sensor cadence and bounded wait for a new sample
are not retries of a failed capacity check.

All existing live guards remain: this does not require18/29GiB after model work
begins or replace the5GiB live floor. The underlying8GiB admission, hard floors,
GPU/shared/paging/error/telemetry checks,90s startup,180s callback and exact Job
ownership/retirement remain. Other callers omit the new optional parameter and
retain their previous policy.

The explicit runner selector is `--cpu24-v2-capacity18-commit29`. It pins the
original capacity declaration, thresholds and visual-case hash. Runtime plan and
complete v2 request still match their predeclarations. Existing v1/v2 selectors
do not silently adopt the new capacity policy. Installed profile/catalog/defaults
were not edited.

## CPU checks and live admission

84 existing/relevant native CPU checks passed with zero failures/errors/skips.
New cases cover initial RAM/commit refusal without spawn; later RAM/commit loss
and invalid/stale telemetry with retirement but no resume; exact threshold passes;
the unchanged5GiB live policy; candidate scope and inability to disable guards.
The dry-run comparison confirms identical request/runtime/vision inputs and only
the additional admission option. The existing ownership fixture uses a harmless
suspended Python child, not a model.

A read-only native probe then observed18.567GiB available RAM and45.024GiB commit
headroom: both newly sufficient without process interruption or cache/config
changes. This single probe did not grant a load; the one subsequent screen took
its own fresh samples:

| Phase | Available physical RAM | Commit headroom | Result |
| --- | ---: | ---: | --- |
| Initial |18.391GiB|44.854GiB|Pass|
| Pre-resume |18.409GiB|44.862GiB|Pass|

## One screen, all outcomes retained

Coding used the exact predeclared v2 prompt with186 registry records. Natural
completion passed the unchanged600-case/large-endpoint oracle and3/3 ordered keys.
It processed8538 uncached prompt tokens, generated3340 tokens including reasoning,
and took88.985s wall /27.625s TTFT. Raw generation54.41t/s includes reasoning; it
is not correct-code TPS or a matched runtime improvement.

Only after coding and native metadata qualification did vision run. The original
640x360 image and fixed question were unchanged, with private expected values
withheld. The visual reply stopped naturally after210 generated tokens and27.953s
wall /24.375s TTFT. It identified the wrong selected menu row; the other four
fields matched. Independent reinspection of the pinned image confirms this is a
visual grounding error, not a reference edit or a missing/truncated answer.
The visual failure remains rejected; no prompt/reference repair or retry ran.

Both requests have unique native IDs and matching client/native usage counts.
The code/vision callback stayed within180s. No resource guard fired: minimum host
available RAM10.909GiB, commit headroom25.848GiB, dedicated GPU headroom1.332GiB,
peak shared growth99.676MiB. These short observations are not sustained-resource
or native Low-worker acceptance. Vision remains unqualified despite the code pass.

Owned model PID22652, action worker and telemetry worker retired with no retirement
error. Final native checks confirmed PID absent, no model process and ports
8082/19082/19083 clear. Exact outgoing request, runtime plan, visual-request recipe,
run-source hashes, installed profile/catalog and frozen oracle were verified.
No TV, voice, unrelated workload or installed runtime change occurred.

## Evidence and remaining scope

Under `D:\Codex\strata\benchmarks\2026-11-08\`:

- `2026-11-08_002948_383727_capacity18-admission-cpu-check`: CPU logs/receipt,
  no-load plan, fresh native probe and repository-check result.
- `2026-11-08_003135_268747_cybertiel-cpu24-v2-capacity18-commit29-code-vision-host-screen`:
  original manifest, both requests/answers/reasoning, image, native metadata,
  guard telemetry/admission records, summary and final verification.

Screen summary SHA256:
`eb8ef057fdd7182c77409a9d457892c1dbb8577df2579e24c5d62c3fb2305fa4`.
Raw screen evidence was1335938bytes before the final verification receipt, below
the128MiB stage bound. No prior failure/declaration was overwritten. Syntax passed
76 Python files and21 PowerShell files;17 pre-existing old-strata documentation
links still fail the full repository check.

Admission work is complete; the overall improvement goal is not. Next independent
work can audit the retained visual grounding failure without inference. Do not
replay this failed screen unchanged, weaken its assertion, or proceed to gameplay.
No correctness-qualified matched speedup, sustained qualification or Doom completion.

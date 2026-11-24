# CPU24/no-op-offload domain-v2 integration and guarded screen

Date: 2026-11-08, 00:19 America/Toronto.

**Outcome: integrated, executed once, stopped by the unchanged RAM guard.**
There is no completed coding answer or correctness verdict. Vision was not
attempted. No matched speedup, sustained qualification, promotion or Doom result.

## Integration and fixed inputs

Explicit selector: `--cpu-gate-up24-noop-domain-v2 --vision-case <declaration>`
in `scripts/benchmarks/cybertiel_ubatch_screen.py`. Existing selectors and the
spent v1 workload remain unchanged. Default invocation does not load a model.

The runner pins the private v2 request file SHA256
`454e9b311ad2277ea95828a58d96d0ef834d7346ed9aa523718587c76c3b34ab`
and the saved CPU24 runtime-plan hash. The transport reconstructs v1 then appends
the hash-gated continuous-domain clarification without resizing the registry.
Before generation it requires the complete request object to match the private
predeclaration; changed seed/sampler/other fields are refused. V2 without an
expected request is refused before network access.

Prompt SHA256 remains the predeclared
`f3286d42023b536b820c3434e3e893f835b610d6ffdf16f30fd8717364333350`.
All 186 registry records, frozen oracle/large-endpoint check and retrieval keys
remain. This is the new prompt workload from the
[offline audit](2026-11-08_cybertiel-cpu24-merge-audit.md), not a v1 runtime control.

CPUgate/up24, ubatch128, no-op-offload, UD-Q4_K_XL weights, matched BF16 projector,
context131072, Q8 target/draft caches, MTP3 and eight threads are unchanged.
Sampler remains temperature0.6/top-k20/top-p0.95/min-p0/seed42, unchanged penalties,
thinking enabled, effort omitted (template medium), output cap8192, cache disabled.

The first no-load preparation check correctly refused an unnormalized saved
preflight observation. Diagnosis found only `device_preflight`, added by the old
guard after device enumeration, not a launch setting. The comparison now removes
only that exact named observation after validating its expected value, compares
all remaining plan fields, and requires actual preflight to observe the same GPU
before loading. No inference occurred in this preparation failure.

Both phases still share the 180s callback with 90s startup. All original admission,
live/hard RAM/commit floors, dedicated GPU reserve, shared-growth, paging, error,
telemetry and ownership stops remain. V2 coding must pass the frozen oracle,
retrieval, natural-stop, request identity and native timing/token consistency
checks before the already-predeclared image can be sent. There is no retry loop.

## One real execution

```text
backend readiness: 19.141 seconds
initial available RAM: 12.348335 GiB
guard stop: physical RAM admission/early-stop limit
minimum available RAM: 4.991623 GiB (5 GiB live threshold)
minimum commit headroom: 19.943367 GiB
minimum dedicated GPU headroom: 1.334900 GiB
peak shared GPU growth: 106.988281 MiB
coding: interrupted; frozen checks not reached
vision: not attempted
```

Native logs show an 8538-token prompt and an interim 175-generated-token progress
line before retirement. There is no completed `measurements.json`, final answer,
complete native usage/timing pair or correctness result. Interim generation rates
are not a qualified performance measurement. Logs and the exact request remain
retained; no complete-answer or partial-reasoning transcript is claimed.

The guard retired the backend, action worker and telemetry worker without a
retirement error. The action's connection-reset error followed owned retirement;
the recorded primary stop is physical RAM, not a tool error or failed oracle.
Final native read-only checks confirmed owned PID10700 absent, no model process,
and ports8082/19082/19083 clear. No unrelated workload was stopped or evicted.
No automatic retry, model restart, voice action or TV operation occurred.

## Verification and retained evidence

Eleven focused native CPU tests passed before inference. Relevant transport tests
exercise both v1/v2 exact requests, unchanged registry size and sampler, refusal
of changed seed before generation, and retention of deliberately invalid code as
an oracle failure. Dry-run verified the pinned runtime settings and guard options.

After execution, the saved outgoing request equals the original v2 declaration;
the actual runtime plan equals the audited CPU24 plan including its GPU observation.
Every source/control hash in the run manifest still matched. Installed profile,
catalog and frozen oracle hashes are unchanged. Syntax checks passed 76 Python
files and 21 PowerShell files; the full repository check retains the same 17
pre-existing links into old `../strata`, not a clean global-check result.

Private root under `D:\Codex\strata\benchmarks\2026-11-08\`:
`2026-11-08_001906_041602_cybertiel-cpu24-noop-domain-v2-code-vision-host-screen`.
It contains the manifest, expected/outgoing requests, guard result, native logs,
summary and `final-verification.json`. Evidence was below the predeclared 128MiB
stage bound. All earlier failed runs and the immutable v2 declaration remain.

Summary SHA256:
`682efce0d1b7aa2f0fcfea94e89b7b5e407a3010b33c6788da9ce642eed62f88`.
Guard result SHA256:
`83efc0b208cf6c1c9f22823cd1216e159bc55efe3da603cf0d9569a00758f8a3`.

Do not replay this screen unchanged, lower guards, or treat unattempted vision as
a gameplay pass. Next independent work is read-only host-memory attribution and
an evidence-based capacity/placement decision; preserve unrelated user workloads.
V2 correctness remains unknown, not failed or passed. Broader goal remains open.

# CyberTiel ubatch64/256 host-only screen

Date: 2026-11-07,22:10–22:16 America/Toronto.

Decision: **no upgrade accepted**. The ubatch128 control stopped at the unchanged
shared-GPU-growth guard. Ubatch64 completed its reply but failed the independent
code oracle. The remaining ubatch256 diagnostic also hit the shared-growth guard.
There is no completed matched performance comparison, correct-code throughput,
sustained resource improvement, or Doom result.

## Scope and reproducibility

New source:

- `scripts/runtime/cybertiel_model.py:ubatch_benchmark_plan` validates the entire
  pinned installed vision profile first, including its matched projector. Only
  physical target ubatch64/128/256 and the owned private port19083 may change.
- `scripts/benchmarks/cybertiel_ubatch_screen.py` defaults to a no-load plan and
  requires `--execute` to run. It reuses the existing allocation guard, coding
  task, native timing extraction and independent interval verifier. A reviewed
  `--candidate-only 256` invocation ran only the previously unattempted candidate;
  it is explicitly unpaired, never a failed-control replay or promotion.
- `scripts/checks/test_cybertiel_ubatch_screen.py` verifies exact argument scope,
  rejection of altered protected settings, stop/retirement rules, and failure
  retention without a speedup label.

Kept CyberTiel UD-Q4_K_XL, the BF16 projector, custom pinned loader,131072 context,
Q8 target/draft caches, MTP3, eight threads, batch512, draft-ubatch32, placement,
and thinking-enabled model-card sampling. No requantization, new dependencies,
builds, on-disk profile/catalog edits, service shutdowns, TV input or guard waivers.
This private host workload is not the native CyberTiel Low worker/provider path.

Each arm: one cold coding/retrieval request targeting8192 occupied prompt tokens,
seed42, temperature0.6, top-k20, top-p0.95, unchanged template thinking enabled,
and at most8192 output tokens. Existing token calibration generated8400 actual
chat prompt tokens for the completed arm. The callback budget was180s, with the
existing90s startup budget. The plan retained8GiB RAM/commit admission,5GiB live
stop,4GiB hard floors,1GiB dedicated GPU reserve, shared-growth thresholds,
paging/error/telemetry watchdogs and owned Job retirement.

The runner refuses a managed admission marker, active GPU hold, conflicting
model/controller/listener, changed profile or unreviewed Vulkan override. It never
starts the shared controller or stops another workload to get a benchmark slot.

## Retained outcomes

| Physical ubatch | Outcome | Completed measurement | Min available RAM / commit headroom |
| --- | --- | --- | --- |
| 128 control | `sustained shared GPU growth`; owned backend retired | None |15.05 /30.78 GiB |
| 64 candidate | Complete natural reply; interval normalization oracle failed; three context keys retrieved |8400 prompt tokens,104.662s prefill at80.26 prompt t/s;3831 generated tokens in65.539s at58.44 raw generated t/s;170.219s wall |12.62 /30.64 GiB |
| 256 unpaired candidate | `shared GPU growth hard limit`; owned backend retired | None |18.23 /30.70 GiB |

Ubatch64 accepted2533/3891 draft tokens (65.10%). Its raw generated rate includes
reasoning and an incorrect final solution; it is **not correct-code TPS**. Its
quality failure cannot be attributed to changing ubatch without a completed
control. No oracle assertions, prompt contracts or verifier were weakened.

Device-wide shared usage began near71.5MiB in all arms. Peaks were214.64MiB
(128),163.42MiB (64), and332.71MiB (256). The guard measures growth relative to
each initial sample: sustained128MiB for0.5s, or immediate256MiB. These totals
do not establish model-specific spill or a driver/GPU fault. Do not lower those
thresholds or describe one surviving incorrect answer as sustained qualification.

All three results report `retired:true`, `telemetry_worker_retired:true`,
`action_worker_retired:true`, no retirement error and no remaining telemetry
errors. A final native read-only check found owned PIDs7720/9884/18272 absent
and protected ports8082/19082/19083 clear. Unrelated Python processes remained.

## Private evidence

Under `D:\Codex\strata\benchmarks\2026-11-07\`:

1. `2026-11-07_221054_746039_cybertiel-ubatch128-64-256-host-screen\`
   retains the control and ubatch64, including logs, raw answer/reasoning,
   oracle error, telemetry, identities, source hashes and summary. It correctly
   leaves256 unattempted because that run stopped on the oracle failure.
2. `2026-11-07_221557_601118_cybertiel-ubatch256-unpaired-host-screen\`
   retains the single subsequent256 diagnostic, with its own manifest and logs.
   The first run was not rewritten and its failed arms were not replayed.

Both summaries state `matched_screen_complete:false`,
`eligible_for_promotion:false`, and `installed_files_unchanged:true`.
Summary SHA-256 values, respectively:

```text
8737a81b626979d9d7d1ea5d03c60e7c95d78cbd063d6a4ae79942d158bd05c6
b3c5f71f2cf1eb5e4cf2cfbe6530f53f632eff37f62990020ab652a3c6511ba8
```

Retained unique evidence:974,335bytes across the two run directories, below the
declared128MiB stage estimate. No weights/binaries were copied, and no unique
failure witness was deleted. Installed profile remains SHA256
`05fbc3caab6f785acec1d6432b7833847bb3df6d95d47036bd3b40f155210a3f`;
catalog remains `9a2472968c4772fdc391cf8a090718164efecfd01c409cf0aec42c71d8df487f`.

## Verification and remaining work

The three focused native Windows CPU tests passed, including the final runner
revision. Repository syntax passed72 Python files and21 PowerShell files; the
whole repository check still fails on17 pre-existing links into `../strata`.
Those unrelated links were not changed. `git diff --check` passed for the changed
candidate files. Verification did not replay the model screens.

The installed profile is retained; neither64 nor256 is promoted. Ubatch-only
tuning did not deliver an accepted improvement under these guards. Any next
host experiment needs a new, explicit memory-placement hypothesis rather than
repeating these failed configurations or relaxing safety/correctness gates.
The matched full/balanced screenshot and Doom comparison still requires the
previously reported physical wake of James/Toshiba. No new wake attempt occurred.
See the [scoped benchmark runbook](../../operations/cybertiel-benchmark.md).

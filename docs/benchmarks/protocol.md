# TPS benchmark and acceptance protocol

The current profile is the control. Keep the exact model, IQ1_M quantization,
Huihui vector/mode/layers, MTP files, 131072 context, reserve0 and <=4 GiB copied
experts. A benchmark request does not authorize new weights, tuning Windows,
stopping other workloads or replaying a rejected kernel diagnostic.

## Run identity and storage

Use America/Toronto dates and a descriptive run ID:
`YYYY-MM-DD_HHMMSS_name-task-variant`. Raw results go to
`D:\Codex\strata\benchmarks\YYYY-MM-DD\<run-id>\`. Each directory contains its
manifest, unique result JSON, config snapshot, generated answers, engine/server
logs and cleanup receipt. Private fixture recipes stay in `benchmarks/fixtures`.
Never overwrite a result or include raw inputs, answers, keys or process logs in Git.

Commit sanitized reports as `docs/benchmarks/results/YYYY-MM-DD_descriptive-name.md`
and optional same-name `.summary.json`. State the real run date for historical
results; do not relabel old measurements as current or rename protected originals.

## Admission and commands

Check current user authorization and GPU holds first. The user deferred model/GPU
benchmarks on 2026-10-28; do not resume without a new explicit instruction.
Preserve active games, model processes and unrelated services. Check C:/D: storage
floors, installed engine/profile identity and host headroom before loading anything.
The current profile previously started successfully with about 23.5 GiB available;
a later attempt starting near 14.1 GiB reached 32 MiB and was cancelled. Until a
separately measured memory change is qualified, require 23 GiB available before
another near-128K run and retain the 1 GiB sustained runtime floor. Never disable
the guard to obtain a performance number.

From the repository root, after model benchmarks are explicitly resumed:

```powershell
$py = 'D:\Codex\strata\candidate-0.1.52\control\python\python.exe'
& $py -B scripts/benchmarks/run.py --name baseline-a --variant baseline --repeat 3
& $py -B scripts/benchmarks/run.py --name mtp-depth-six-a --variant spec6 --repeat 3
& $py -B scripts/benchmarks/analyze.py CANDIDATE_DIRECTORY --control BASELINE_DIRECTORY
```

`--dry-run` checks admission and prints a manifest without loading a model.
The runner uses isolated localhost18082. It never replaces the installed profile.
The current candidates change only MTP depth (spec3/spec6) or async swaps (adapt48).
Review a different candidate's mechanism and protected settings before adding it.
The effective engine settings must also be reported: lookup-chain can make the
reported verify window larger than the configured MTP depth.

## Evidence needed for each answer

- Same frozen prompt bytes, input recipe, source/verifier hashes, sampling and
  task; actual input near 128K and total occupancy <=131072.
- Natural stop, complete independent correctness pass and exact ordered retrieval
  of all three context keys. No oracle or protected fixture injection into prompts.
- Exactly one new engine request ID per answer, matching engine/client token
  counts. Never match timing solely by output-token count or reuse an earlier ID.
- No reasoning output in the correct-code TPS numerator. Corrections and reasoning
  fallback are separate quality measurements, with their own latency/output cost.
- Positive unload, supervisor/descendant retirement and unchanged installed-profile
  hash. Reconcile scratch in finally; preserve every failed safety check exactly.

Compute pooled TPS as total eligible generated tokens / total raw engine decode
seconds. If any scheduled answer fails a gate, the complete-run aggregate is
unavailable. Retain all failed positions and raw rates; do not cherry-pick.

## Screening, acceptance and tradeoffs

A three-repeat screening run is exploratory. Before accepting an upgrade, use at
least two fresh matched control/candidate pairs with the same repeat count and
interleaved ordering (A/B, then B/A). Predeclare the candidate and decision rule.
The initial target is >=5% pooled and paired-geometric decode improvement across
the complete matched set, with the spread and every ordered position disclosed.
A marginal/noisy result needs more evidence, not a favorable label.

The acceptance report must compare:

| Dimension | Required evidence |
| --- | --- |
| Decode | All positions, output lengths, raw decode times, pooled and paired rates |
| Latency | Fresh load, fresh TTFT, warm TTFT, prefill rate and reused-token counts |
| Memory | Engine peak private/working set, minimum host availability, loaded VRAM/headroom and copied experts |
| Quality | Interval oracle/recall, matched graph/cache first-answer results, unchanged correction workflow |
| Integration | Real scoped OpenCode edits, diff/tests, saved-session reopen when relevant |
| Lifecycle | Cancellation, safe retry, unload/reload, final descendant/supervisor state |
| Recovery | Exact before profile/hash, reversible staging and unchanged model assets |

Disclose quality, latency, memory, output-length, determinism and cleanup tradeoffs,
including no observed change or untested dimensions. Material regressions prevent
automatic promotion and require a concrete reviewed decision. The user's earlier
acceptance of buffered RAM is not permission for additional unmeasured regressions.

Only then stage the selected profile with exact hash checks and a dated acceptance
report linking its comparisons, native/lifecycle evidence, limitations and recovery.
Keep the working profile on rejection, failure or an unclosed gate.

The pinned upstream [engine reference](https://github.com/Niko1221/Strata/blob/v0.2.7/docs/DETAILS.md)
documents speculation, async adaptation and their hardware-dependent tradeoffs.
Its tables do not establish acceptance on this machine.

## 2026-10-29 authorized model qualification

The explicit implementation request resumes only the planned Coder/Qwen3.6 Q4
comparison. `compare_models.py` uses the same frozen oracle and exact near128K
prompt, with matched4K/32K/near128K inputs, three-repeat screening and A/B then B/A
acceptance ordering. The existing within-model runner/analysis remains strict;
model comparison does not permit weakening its protected assertions. Configuration
context stays131072. Default admission requires23GiB available. The user's later
"test as is" instruction permits `--system-load` for this normal-load trial only;
the sustained1GiB benchmark RAM floor remains. Interactive loading is unchanged.
Preserve pre-existing active native sessions, all failures, current default and
original profile hash. Cross-model reports must also compare completion time,
quality, output lengths, prefill, actual RAM/VRAM and lifecycle.

The current comparison explicitly matches temperature0, top_k1, top_p1, min_p0,
repetition_penalty1, frequency_penalty0 and presence_penalty0 on both models,
recording the values as `matched_sampling`. This permits Qwen3.6's greedy MTP
path; inherited family penalties would disable it despite `--mtp 2`. The failed
earlier normal-load screens are preserved under their original source hashes;
they establish no MTP throughput result. No frozen verifier/assertion changes.

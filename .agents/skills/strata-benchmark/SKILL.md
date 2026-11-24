---
name: strata-benchmark
description: Run and compare native Strata TPS experiments, preserving frozen correctness checks and reporting performance tradeoffs before accepting a profile.
---
# Strata benchmarks

Read `docs/benchmarks/protocol.md` and current `docs/operations/status.md` from the
repository root. Confirm whether the user has resumed model benchmarks; a TPS
question or CPU-only repository check does not override an explicit hold.

Use `scripts/benchmarks/run.py` with the installed D: Python and a descriptive name.
It records Toronto date/time, source/profile/engine/fixture hashes and a private run
directory. `--dry-run` performs admission only. Never execute scripts/history to
recreate a benchmark. Reuse the frozen fixture and verifiers; do not expose oracle
implementations or private keys to the model or inject skills into its prompt.

Compare with `scripts/benchmarks/analyze.py CANDIDATE --control BASELINE`. Every
request needs its own new engine ID, matching token counts, a natural complete
answer, independent correctness, ordered recall and actual near-128K occupancy.
Use raw token counts/decode milliseconds. A failed request makes the whole-run
correct-coding aggregate unavailable; do not select only passing or fastest repeats.

Record every failed/aborted run and disclose RAM/VRAM, load/TTFT, output lengths,
quality and lifecycle tradeoffs. Screening is not acceptance. Follow the matched
fresh-run and promotion gates in the protocol; leave the installed profile unchanged
until those gates close. Publish a dated descriptive sanitized report; raw outputs,
protected input recipes and process evidence stay private under the D: root.

## Authorized model comparison

The 2026-10-29 implementation request resumes only the planned Coder/Qwen3.6
qualification. Use compare_models.py for matched 4K/32K/near-128K input screens
and acceptance ordering; keep the configured context131072. Preserve frozen
verifiers and the exact near-128K prompt. Match task/prompt/sampling/repeats,
count only independently correct natural completions, retain every failure and
report load/TTFT/decode/task time plus actual RAM/VRAM. Published Q3 short-context
RX7900XT rates are references, not Q4/128K acceptance. Current Coder remains the
default if speed, correctness or lifecycle regresses. Preserve active user work.

For the explicitly authorized2026-10-29 normal-load trial, the user's "test as is"
instruction permits `--system-load`, bypassing only the23GiB preflight. Retain the
sustained1GiB benchmark RAM floor. Do not impose these benchmark admission rules
on ordinary interactive model loading or describe a guarded failure as a TPS gain.

Reconcile completed agent-owned native qualification locations before a fresh
screen. An idle OpenCode location can retain substantial RAM after its CLI exits.
After verifying its exact owned path and absence of active sessions, evict that
location through the native debug/location API; preserve histories and every
user location. Record the cleanup and measured headroom. Do not clear unrelated
caches or stop workloads to make a benchmark pass.

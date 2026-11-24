# CyberTiel performance handoff

Start with `HANDOFF.md`. It is written for a reviewer with **repository access
only** (cloud computer, no `D:`/`F:`, no build or model execution).

- `HANDOFF.md`: full research brief, measurements, prompt-cache mechanics,
  hypotheses, constraints and required plan format.
- `measurements.json`: machine-readable summary of every number.
- `IMPLEMENTATION_PLAN.md`: completed research plan for a separately authorized
  local executor, with exact source changes, independent A/B phases, acceptance
  gates, guard preservation, rollback and falsification.
- `evidence/`: raw plans, server logs, UI summaries/telemetry and the accepted
  2026-11-08 run. Logs are `.txt`; the API-key line is redacted.
- `implementation/OUTCOME.md`: executor result, guard-blocked outcome, C1-C7
  status and the copied replay evidence.

The task is research and design: inspect the repository, rank the hypotheses,
and produce one ordered one-shot implementation plan for a separate executor.
Do not run benchmarks, build the engine or request host access.

Key conclusion to start from: prompt caching works (15K cold 76.578 s -> warm
0.157 s), but decode/prefill are ~3x below the accepted 2026-11-08 baseline with
identical argv, engine and model bytes. Cache flags and CPU17 were ruled out;
host state is the leading unproven hypothesis.

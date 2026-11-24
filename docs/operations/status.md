# interfence-engine status

Full prior status log (verbatim, through 2026-11-15):
`../history/history-2026-11-15-status-log.md`. Current goal, evidence and next
action live in the monorepo root `HANDOFF.md`.

## Current — 2026-11-15

- Private host-RAM adapter `vulkan-admission-mtp-host-ram-v1` is active on the
  managed controller (26 pins); public binding, guards and profiles unchanged.
- Real native OpenCode work and the frozen same-engine 8K/12K sequence PASS, with
  same-engine RAM recovery to original OS limits. Unpaired ~40 tok/s decode and
  294–328 tok/s prefill are observations, not a qualified speed result.
- No causal pressure-prevention claim (zero RAM-admission waits). ChatGPT being
  open is not a requirement (owner, 2026-11-15).
- Next: fresh matched decode qualification, then prefill. Five earlier speed
  schedules remain stopped.
- Live record: [adaptive RAM live](2026-11-14-adaptive-ram-live.md).

## Benchmark evidence

Benchmark reports are preserved in [the results index](../benchmarks/results/README.md).
The latest complete matched host result is
[74.03 TPS with real vision](../benchmarks/results/2026-11-08_cybertiel-70tps-cpuvision-win.md)
(host benchmark only; it failed native multi-turn VRAM admission). Configured
131072 context is not proof of occupied-context or broad vision quality. The
[protocol](../benchmarks/protocol.md) governs future comparisons.

## Open gates

- Matched decode/prefill improvement under the current runtime.
- Occupied near-128K and broad image quality remain unclaimed.
- Physical VRAM-page migration is not qualified.

# 2026-10-28 — Standalone baseline stopped by the RAM guard

**Decision: no TPS result and no accepted upgrade.** The user deferred further
model/GPU benchmarks after this run. The qualified installed profile is unchanged.

Run: `2026-10-28_221931_matched-baseline-a-intervals-baseline` (America/Toronto).
Private evidence is in the same-named directory under
`D:\Codex\strata\benchmarks\2026-10-28\`.

| Item | Observation |
| --- | --- |
| Engine | Pinned 0.1.52, SHA256 66a4cb9324bac4b7e332bf9d03d7cf31774f3cb1979ef0593c0ddec8f8557cc2 |
| Installed profile | SHA256 fc6e84e8e6f8ac335a669d0ed88df61a202b3725a8f86564e4f79ca1e7206c24; unchanged |
| Configuration | IQ1_M/Huihui/MTP, context131072, reserve0, copied experts3.5GiB, async adaptation1 |
| Workload | Original frozen interval recipe; 2883 registry records and identical prompt hash |
| Input tokens | Count endpoint127995; engine generation input127955; no completed output |
| Model load | 17.36 seconds; generation TTFT unavailable |
| Host memory | Engine startup available14.1GiB; sustained floor1GiB; minimum observed33,787,904 bytes (32.22MiB) |
| Partial-run engine peaks | Working set15.24GiB; private15.75GiB before cancellation; not comparable with a complete-run peak |
| Loaded VRAM headroom | 115MiB; recorded separately from the explicit zero reserve |
| Effective speculation | Configured MTP depth4; engine reports verify window6 and MTP maximum4 |
| Completion | Cancelled during prefill; no correctness, decode TPS or TTFT acceptance |
| Lifecycle | Final unload succeeded, no engine descendants, owned supervisor stopped |
| Cleanup | Run-owned scratch removed: 0 file bytes; no retained scratch exception |

The guard closed the owned request after three low-memory samples. The client
reported connection-aborted10053 as a consequence; the explicit memory-guard
receipt establishes why the harness cancelled it. This is not evidence of a new
driver or hardware fault. Other workloads, pagefile and tuning were untouched.

Compared with the earlier successful run's approximately23.5GiB available at
startup, this attempt began with substantially less headroom. Current candidates
must wait for host availability; the guard is retained. Fresh baseline and matched
candidate pairs, quality/integration/lifecycle gates, and a complete tradeoff report
remain open. No additional TPS gain is claimed.

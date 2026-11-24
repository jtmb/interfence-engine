# Host commitment and delayed release — 2026-11-11

## Outcome and correction

**Delayed release is real; a live-model ejection fix is not qualified.** The new
paired measurements show that a128MiB Vulkan allocation increases the limiting
resource, system-wide commit, by about134–136MB. Quiet traces then observe backing
release around3.08s without another owned Vulkan call.

This **supersedes the earlier claim that a tiny buffer create/destroy caused the
raw-driver saving**. In the paired run, private backing had already dropped by
136,835,072 bytes **before the flush command was sent**; that command's immediate
private and system-commit deltas were both zero. Earlier coarse snapshots did not
establish causality. Original results, binaries, source versions and failures stay
unchanged; their causal interpretation is corrected, not promoted.

The longer baseline GGML fixture also shows delayed private-charge reductions,
so one-second results cannot establish that it never returns commitment. However,
global counters remain affected by preserved workloads, the magnitude is small
relative to the real model, and no sustained correct-inference run exists. No
native candidate, cleanup hint or descriptor treatment was activated for clients.

## Resource actually measured

`windows_memory_census.host_memory_sample()` reads `K32GetPerformanceInfo` and
scales page counts into system `CommitTotal`, `CommitLimit`, commit headroom and
physical availability. Unknown/invalid results are errors, never zero. It neither
reads memory contents nor changes residency, protections, pagefiles or allocation.

The direct runner brackets each command with these counters and separate child/
observer private readings, before slow region censuses/GPU-counter subprocesses.
Three explicit idle controls expose host movement. The first startup interval is
not an isolated allocation. Process PrivateUsage and GPU commitment remain
separate, potentially overlapping gauges: **do not add them**.

Both direct measurements use the same SHA-pinned nativev4 binary, actual
host-visible/device-local memory and persistent mapping with implicit unmap/
memory-first retirement. Only observation changes. Both pass two GPU endpoint
checks and positively retire their owned Jobs. These are not model quality tests.
Their39 phase censuses are complete with successful allocation-charge queries.

| Probe /allocation | Immediate system commit increase | Immediate child private increase |
| --- | ---: | ---: |
| Paired persistent-map /first | 135,176,192 | 134,479,872 |
| Paired persistent-map /reuse | 133,824,512 | 134,475,776 |
| Quiet release /first | 135,299,072 | 134,479,872 |
| Quiet release /reuse | 136,323,072 | 134,475,776 |

Observer-private deltas are zero at these calls and commit limits stay unchanged.
These paired observations support a real host-commit cost, not merely reserved
virtual space or double-counted GPU bookkeeping. Other live processes still exist;
they are not a proof that every byte of a whole-window delta belongs to this child.

## Quiet raw-driver timeline

After each quiescent free, the second probe samples child PrivateUsage and system
commit about every50ms for six seconds. There are **no further child commands,
owned Vulkan calls or GPU-counter subprocesses during each window**. The existing
resource watchdog remains active and all user workloads continue normally.

Each window has107 samples. The two main drops are:

| Window | Elapsed after observation starts | Child private delta | Paired system commit delta |
| --- | ---: | ---: | ---: |
| First release | 3.079s | −134,475,776 | −134,549,504 |
| Reuse release | 3.078s | −134,475,776 | −133,971,968 |

This is an observed delay, **not a universal driver deadline or a reason to sleep
instead of retaining emergency protections**. The first window's *total* system
commit change was **+405,213,184 bytes**, despite this child releasing backing.
Unrelated activity can therefore overwhelm its release. Whole-window net changes
must not be relabeled isolated treatment savings or headroom guarantees.

## Six-second baseline GGML result

Nativev8 adds host-limit/headroom telemetry while preserving the first ten control
values. Fourteen-value callers receive the additive fields; missing host metadata
fails the new fixture rather than becoming a zero. The policy's pressure decisions
are otherwise unchanged. Native policy CPU assertions passed during the build.

One declared bounded run used **baseline release only**, without descriptor reset
or deferred flush:

```text
verify_native_workspace.py --label synthetic-vulkan-host-settle-v8
  --manifest D:\Codex\strata\model-setup\2026-11-10-native-workspace-v1\build-host-settle-v8-receipt.json
  --settle-ms 6000
state: passed_synthetic_not_model_accepted; exit: 0; job_retired: true
```

Fresh admission required at least2GiB+256MiB RAM/commit headroom and1GiB+256MiB
free GPU memory. The200MB emergencies and owned watchdog remained in force. No
coordinator build/test ran concurrently with this host-attribution measurement.

| Round | Native workspace released | Immediate private decrease | Six-second private decrease | Six-second system commit decrease |
| --- | ---: | ---: | ---: | ---: |
| 0 | 21,505,024 | 0 | 19,431,424 | **−18,042,880** (increase) |
| 1 | 53,478,400 | 2,109,440 | 55,652,352 | 69,332,992 |
| 2 | 53,478,400 | 0 | 19,402,752 | 13,135,872 |

All three immediate system-commit deltas were zero. Recorded host limits stayed
57,366,630,400 bytes; event telemetry also verifies unchanged before/after limits.
Full persistent input bytes and full output hashes are unchanged across rebuilds,
and **192 independent numeric references pass**. Repeated round decreases are
**not summed** as concurrent capacity; they concern released/rebuilt allocations.

No graph, allocation or input readback occurs during each quiet wait. However,
the settled endpoint invokes normal synchronized `control(backend,1,...)`. Unlike
the raw timeline, it neither determines the exact release time nor excludes an
effect from that subsequent measurement call. No causal claim about the flush or
descriptor reset can be inferred; both are disabled in this run.

The earlier real-model diagnostic observed only7.661MB conservative summed context
peaks against19.466GB private peak. The synthetic55.65MB maximum is not a bound on
real-model savings, a material solution to multi-GB pressure or a near128K result.
Adding six seconds to this diagnostic is **not a deployed pause or latency policy**.

## Evidence admission and remaining gate

`analyze_native_workspace.py` validates complete ordered rounds, native release,
paired host metadata and input/output/reference evidence. Its signed deltas retain
global increases; it explicitly leaves host isolation and model acceptance false.
The runner now waits for exact Job accounting even after a clean native exit.
CPU tests cover missing/invalid metadata, time mismatch, data/reference failures,
counter-limit movement and nonadditive interpretation.

Current full CPU suite: **289 passes /one deliberate ownership skip (290
scheduled)**. Native policy assertions and the explicit GPU fixtures are separate
evidence, not implied by CPU checks. Historical28 frozen-declaration refusals stay
unchanged; no test or original failure was waived to force a pass.

Repository checks pass133 Python syntax files /20 skills /22 PowerShell files.
All214 protected hashes and25 deployed module hashes match. Both direct probes
and the native fixture have positive Job retirement and their exact PIDs are
absent. Final controller is idle/unloaded with no private backend listener; the
replacement goal ID/objective/status/budget remain unchanged. CPU fixture outputs
are verified absent. Reusable builds remain in their original declared stages
for the ongoing persistent-allocation investigation; no broad cleanup occurred.

The final source-pin audit initially failed on **build-receipt metadata**, not on
runtime binary hashes: thev8 receipt inherited old backslash-path header hashes
and appended current forward-slash keys for the same two files. All12 runtime
file pins, the fixture pin, unchanged native source pins and independently checked
reviewed/staged updated headers match. The original manifest remains internally
inconsistent and is **not rewritten or reported all-green**. Its exact stale
entries, current canonical pins and basis are preserved in the append-only
`build-host-settle-v8-source-pin-reconciliation.json`; the failed closeout check
is retained as `host-closeout-source-pin-investigation.json`. No rebuild or
native probe rerun was used to conceal that failure. Future incremental receipts
must avoid retaining conflicting path aliases rather than silently choosing one.

No full-model retry is justified by this small synthetic result. Next work must
address the **dominant persistent allocation classes** with a source-backed,
separately declared treatment and ownership/data-preserving measurements. Do not
keep cycling tiny cleanup hints, decommit driver-owned regions, reduce model
settings, close workloads, weaken emergencies or resume the replaced goal.
Only a meaningful demonstrated host-resource improvement can justify a changed
full-model treatment followed by sustained correct guarded inference. Overall
ejection prevention remains open; no zero-stop guarantee is claimed.

Private reproducible evidence:

- Direct root: `D:\Codex\strata\model-setup\2026-11-10-commit-attribution-v1\direct-vulkan-v1`.
  `host-commit-comparison.json` is reproduced by the retained read-only
  `analyze_host_commit.py`; both `host-commit-*` runs retain every census/timeline.
- Native root: `D:\Codex\strata\model-setup\2026-11-10-native-workspace-v1`.
  `synthetic-vulkan-host-settle-v8.result.json`, its stdout/stderr and
  `host-settle-v8-analysis.json`; immutable manifest `build-host-settle-v8-receipt.json`.
- Original real failure SHA256 remains
  `aa4586dc1007e6bbf85d8f5a3d87d71871cdcae18a917dfab1a9c3a51b3b84ef`:
  ready25.296s,4,354,048-byte commit headroom, zero inference and positive retirement.
  Its missing real-model census is not retroactively supplied by synthetic results.

Ordinary clients still use the original25-file recovery-accounting deployment.
No controller restart, production native/profile/catalog change, model load,
inference, goal action, credential change, workload closure, commit, push or CI
was performed in this measurement stage.

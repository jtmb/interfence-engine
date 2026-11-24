# CPU24/v2 read-only memory attribution and capacity predeclaration

Date: 2026-11-08, 00:23 America/Toronto. **No inference or workload interruption.**

## Finding

The current Windows snapshot has 31.93GiB physical RAM, 11.883GiB available and
38.236GiB commit headroom. No model process or listener on8082/19082/19083 was
present. The active blocker for another comparable load is physical capacity,
not commit capacity or evidence that the v2 public contract is incorrect.

Largest observed working set: `vmmemWSL`, 9.272GiB, with11.228GiB private commit.
Windows memory compression accounts for a further1.404GiB working set. These
are observations, not permission to trim, terminate or reconfigure either.

Inside the current Ubuntu view, guest MemAvailable is13.401GiB, Cached7.288GiB,
SReclaimable1.066GiB and swap use zero. The two largest OpenCode process PSS
readings sum to approximately0.906GiB. That is not the entire WSL VM, and the
VM's working set is not all active application memory. Guest available/cache
counters cannot be substituted for Windows available physical bytes.

Coverage limits: the Windows process snapshot could not read every protected
process; the private receipt records coverage/errors. Ubuntu is one distro's
process view, not all WSL distributions. RSS overlaps shared pages and cannot be
summed into exclusive physical ownership. PSS apportions current mappings;
private commit is not resident RAM. Current snapshots cannot retrospectively
identify which unrelated process caused the stopped run's baseline change.

## Retained-run comparison

Same CPU24/no-op-offload runtime, different versioned prompt and host conditions:

| Observation | V1 completed coding reply | V2 RAM-interrupted reply |
| --- | ---: | ---: |
| Initial available RAM |18.070GiB|12.348GiB|
| Minimum available RAM |9.720GiB|4.992GiB|
| Host available-RAM drawdown |8.350GiB|7.357GiB|
| Host commit-headroom drawdown |19.532GiB|18.848GiB|
| Owned peak working set |7.150GiB|7.130GiB|
| Owned peak private commit |18.373GiB|18.397GiB|

The V1 reply failed the frozen oracle; its completed coding phase is useful for
resource planning only, not quality acceptance. V2 stopped early, making its
drawdown a lower bound rather than a full-task estimate. These host-wide deltas
are not exclusively attributable model allocations. Similar observed owned
working sets/private commitments do not establish a leak or its absence.

V2 GPU headroom reached1.334900GiB, leaving only0.334900GiB above the unchanged
1GiB reserve. Moving more gate/up weights onto CPU would worsen the observed RAM
problem; reversing a pair back to GPU consumes most of that slack. The earlier
CPU23 native vision reserve failure remains retained. No new placement guess is
justified by these counters, and no runtime placement change is selected here.

## Distinct capacity treatment, declaration only

ID: **`cpu24-v2-capacity18-commit29-v1`**.

Keep the exact v2 request, CPU24/no-op-offload plan, registry, model, projector,
context, caches, MTP, threads, sampler and original visual case. Add strictly
stronger initial admission requirements for this candidate only:

- Windows available physical RAM **at least18GiB**.
- Windows commit headroom **at least29GiB**.
- Check fresh native guard telemetry at initial admission **and pre-resume**;
  refuse missing/stale samples or an unmet floor without executing model work.
- No polling, automatic process cleanup, cache purge or retry/load loop.

Derivation, rounded upward to whole GiB:

```text
RAM:    ceil(8.350 measured drawdown + 5 live floor + 2 host variation + 2 vision) =18GiB
commit: ceil(19.532 measured drawdown + 5 live floor + 2 host variation + 2 vision) =29GiB
```

The two2GiB allowances are explicit planning margins, **not measured visual
consumption or proof of sufficiency**. Vision-time and sustained resource behavior
remain unknown. Underlying8GiB admission,5GiB live stop,4GiB hard floors, GPU,
shared-growth, paging, error, telemetry and ownership guards remain unchanged.
This is a different host-capacity treatment, not a new runtime optimization.

At the captured baseline, admission fails by **6.117GiB of physical RAM**.
Commit passes. The candidate is **not integrated or executed**. No attempt was
made to manufacture headroom by closing user processes, evicting sessions,
trimming working sets, dropping guest caches, shutting down WSL distributions,
changing WSL configuration/pagefile or modifying service/device state.

Future scope, only after implementation/CPU checks and actual capacity admission:
one fresh bounded load; exact v2 coding oracle/retrieval/natural-stop/native
metadata first, then the original predeclared vision phase only on a pass.
Retain90s startup and180s shared callback, every failure and skipped phase.
No retries or gameplay/default changes follow from this declaration. Any matched
runtime comparison must use identical request bytes and capacity policy on both
arms; changed host baselines are not a matched performance control.

## Evidence and verification

Private root under `D:\Codex\strata\benchmarks\2026-11-08\`:
`2026-11-08_002339_933492_cpu24-v2-readonly-memory-attribution`.

- `windows-memory.json`: read-only host/process counters, coverage, historical
  run identities/hashes and measured deltas; no command lines or environment.
- `ubuntu-memory.json`: bounded read-only meminfo/process RSS/PSS snapshot.
- `capacity-candidate-predeclared.json`: exact thresholds/formula, fixed input
  hashes, current admission refusal, tradeoffs and later acceptance limits.

Declaration SHA256:
`cdad6a18b116bcd1b69058e1cd38082aeb245fd76508ad377502794cbfbbd52b`.
The three files total26387bytes, below the512KiB stage estimate. Historical run
hashes, exact request/runtime-plan hashes, installed profile/catalog and frozen
oracle were verified. Threshold arithmetic and current refusal were asserted.
No executable source changed, so unchanged inference suites were not repeated.

See the [retained RAM-stopped screen](2026-11-08_cybertiel-domain-v2-screen.md).
No correctness-qualified speedup, vision qualification, sustained resources or
Doom completion is established. No model/controller/gameplay worker was started.

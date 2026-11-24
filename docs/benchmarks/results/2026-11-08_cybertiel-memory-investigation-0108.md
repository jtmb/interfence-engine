# Memory-pressure investigation — read-only inventory

Date: 2026-11-08, 01:08 America/Toronto. **No inference, workload interruption,
cache trim, process cleanup, configuration change or TV/voice action.**

## Current host composition

One process/memory inventory snapshot found:

```text
physical total:       31.927 GiB
physical available:   17.542 GiB (still below the candidate's 18 GiB gate)
commit:               19.588 GiB used / 63.854 GiB limit
commit headroom:      44.266 GiB
system cache:         17.561 GiB
memory compression:    1.298 GiB resident process working set
```

Relative to the retained 00:23 snapshot, physical available increased by 5.659 GiB.
The largest observed change is `vmmemWSL`: working set fell from 9.272 GiB to
3.394 GiB, a decrease of 5.878 GiB. That suggests the VM has already released a
large share of guest memory; Windows free/standby accounting does not map one-for-one
onto that release, and the snapshot does not prove a leak or identify a single app
change. Other top resident processes are browser/application processes (Brave,
ChatGPT/codex), system/service processes, and Windows shell components. Working
sets overlap shared pages, so they must not be summed as exclusive physical RAM.

The most relevant interpretation is that additional capacity is **not hidden in a
large resident model process**: no CyberTiel model process is present, and the
retained 18/29 admission policy is conservative. The candidate's initial
admission floor remains a risk allocation designed to survive coding plus visual
phases; it is not a proven minimum physical memory requirement. The guard was
not lowered because the agent cannot authorize that change.

## Evidence

- Current one-shot inventory:
  `D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_010805_517328_memory-investigation\windows-memory-investigation.json`
  SHA256 `a17a98b4cfe7a6a5e2e59cd0d1add4d0b50dd38359cb79ca06ed0372f287f6e4`.
- Earlier composition:
  `D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_002339_933492_cpu24-v2-readonly-memory-attribution\windows-memory.json`.
- Earlier capability admission report:
  [CPU24/v2 read-only memory attribution and capacity predeclaration](2026-11-08_cybertiel-capacity-attribution.md).

## Consequence

The screen remains blocked by host capacity conditions, not by a user-only action.
No instruction is given to close applications. A later screen still requires fresh
18 GiB RAM / 29 GiB commit headroom at both candidate admission gates and actual
image-token evidence. No code, guard, model setting or TV setup was changed here.

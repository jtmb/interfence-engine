# CyberTiel inference improvement: execution preflight

Date: 2026-11-07, approximately21:55 America/Toronto.

Decision: retain the installed profile. No optimization is promoted and no new
inference or benchmark ran during this preflight. The first planned comparison,
full versus balanced observations through the real CyberTiel Low gameplay path,
is blocked on the explicitly requested Toshiba/James TV.

## Verified host state

Read-only Windows checks returned:

```text
availableRamGiB: 19.636653900146484
C: free bytes: 52794834944
D: free bytes: 378951401472
strata-latest.ps1 -Action Status:
{"status":"stopped","version":"0.1.52"}
```

The queried Windows process inventory contained no llama-server process. No
controller/model was started, stopped, or replaced. Existing unrelated Python
processes were preserved. The installed D: Python and D: task temporary directory
both exist. Disk/headroom readings are preflight observations, not sustained
admission or runtime qualification.

Installed vision profile SHA-256:
`05fbc3caab6f785acec1d6432b7833847bb3df6d95d47036bd3b40f155210a3f`.

## Reused existing CyberTiel evidence

These are earlier text-only runs under
`D:\Codex\strata\benchmarks\2026-11-07\`, not fresh execution in this turn.
Each inspected arm reports `bounded_inference_completed`, `retired:true`, and no
retirement error. None includes `--mmproj`; none qualifies the installed vision
profile or real Doom behavior. The old receipts do not contain the current
explicit GPU-reserve/shared-growth guard fields, so those settings cannot be
established from absent fields.

| Existing run directory suffix | Baseline pooled decode t/s | Candidate pooled decode t/s | Change | Decision |
| --- | ---: | ---: | ---: | --- |
| `153106_cybertiel-mtp3-vs-4-screen` | 47.074 | 42.878 | -8.91% | Keep MTP3; MTP4 does not improve this screen. |
| `160003_cybertiel-mtp3-vs-mtp3-decode-threads6-quick-screen` | 51.578 | 51.279 | -0.58% | No useful gain established. |
| `160311_cybertiel-mtp3-vs-mtp3-decode-threads12-quick-screen` | 49.694 | 47.457 | -4.50% | No useful gain established. |
| `160607_cybertiel-mtp3-vs-mtp3-cpu-experts14-quick-screen` | 51.317 | 50.512 | -1.57% | No useful gain established. |
| `161025_cybertiel-mtp3-vs-mtp2-quick-screen` | 53.012 | 51.854 | -2.18% | Keep MTP3. |
| `161909_cybertiel-mtp3-vs-mtp3-cpu-repack-vulkan-chunk-fix-quick-screen` | 50.425 | 49.033 | -2.76% | Do not repeat this unchanged repacking candidate. |

All directory names above begin `2026-11-07_`. Rates are taken from their existing
`summary.json`; these are reported native decode rates, not newly accepted
correct-code TPS aggregates. The first screen reports8/8 correctness for each
variant; quick screens report2/2. Most are only one matched pair. Repacking used
a separate loader candidate for both arms, not the installed vision loader.

Repacking's positive paired-geometric statistic (+16.72%) disagrees with its
negative pooled change and does not justify a promotion. Candidate mean task
wall time was51.336s versus30.758s for its control. Output length, prefill depth,
and workload differ from the proposed sustained visual task; raw decode alone
is insufficient.

Summary SHA-256 values, in table order:

```text
3c862977042393c1dd861d52410974356968832b1c50cc2d689e172a5154cf38
0133322ff25b8daa067bcc870bad89b5ca59dfbd47ca1aa8428cba200a7b985d
c5cfaad8ef8d311be361b2364d3906fe09c6a94570069e6dc40fe4e44508c30f
2e872aede0fb4e4b9f2eb3898e1449fc5595f3f6b14012764714ed87a23f742d
5e2a1ab11d0bc0b76021f8014ff3f177187e9e787ddc39eb7b787a6beb9ceedd
6ac833bb11dcdebe258c8bc61531cfea81599a2b87361ee38caef564dd88c298
```

## Target-readiness blocker

Known-device discovery selected James at192.168.0.3. It reported ADB closed;
no other TV was selected or woken. Exactly two explicit calls to
`firetv_wake(ip="192.168.0.3")` returned the same result:

```json
{
  "ok": false,
  "method": "wol",
  "ip": "192.168.0.3",
  "mac": "08:97:98:32:5c:dc",
  "packets_sent": true,
  "online": false,
  "awake": null,
  "display_on": null,
  "error": "Wake not verified; target ADB/power unavailable or display did not wake. No other TV contacted."
}
```

Follow-up read-only status reported:

```text
selected_ip: 192.168.0.3
connected: false
adb_port_open: false
adb could not connect to 192.168.0.3:5555:
failed to connect to '192.168.0.3:5555': Connection refused
```

This does not establish why the TV is unavailable, whether it is powered off,
or whether ADB Debugging is disabled. No identity/awake-display verification,
RetroArch launch, controller connection, screenshot comparison, or gameplay
occurred. No third wake or alternate-TV substitution is permitted.

Required owner action: wake **James/Toshiba** using its physical remote and leave
the display on. Resume by verifying that same TV's live address, model/serial,
ADB connection, awake/display state, and foreground RetroArch. If ADB remains
unavailable after physical wake, resolve that observed connection failure before
any controller use; do not reset pairing or infer its cause.

## Guard discrepancy to resolve before inference

Current `scripts/runtime/guarded_qwen_backend.py`, `GuardedQwen.work`, passes:

```python
extra_startup_reserve=False,
require_dedicated_vram_reserve=self.family != 'cybertiel',
limit_shared_gpu_growth=self.family != 'cybertiel'
```

Thus the existing managed CyberTiel path is not the guard contract in
`INTERFENCE-IMPROVEMENT-PLAN.md`:8GiB benchmark startup admission,5GiB live stop,
4GiB hard RAM/commit floors, GPU reserve, paging/shared-growth/error checks.
The earlier setup-only removal of interactive startup reserve is distinct from
benchmark policy. This report changes neither runtime nor policy.

Do not use that managed path unchanged and claim acceptance under the plan's
guards. Before a real native-worker comparison, provide a scoped benchmark path
that retains those protections without changing unrelated interactive behavior.
The existing allocation guard's benchmark defaults retain the startup reserve,
GPU reserve, and shared-growth checks. Its guarded private screens cannot simply
be relabeled native-provider gameplay acceptance.

## Next bounded work

After the target is available, use the prepared scoped mode described below,
then execute the planned matched full/balanced gameplay comparison. Keep weights, projector,
131072 context, MTP3, Q8 caches, eight threads, sampling, generic guidance,
difficulty, and resource stops unchanged. Microbatch64/256 and small gate/up
placement changes remain untested candidates in this plan; do not rerun rejected
text screens or broaden into unrelated model/backend work.

The overall improvement objective is **not complete**: no matched screenshot
speedup, sustained resource improvement, or Doom completion has been established.

## Scoped guard-path implementation and CPU qualification

Follow-up at approximately22:05 America/Toronto: the Ubuntu workbench now has
`model_controller.py --cybertiel-benchmark-seconds 900`, requiring an explicit
allowlisted CyberTiel initial model. It narrows only the process-local catalog
and forwards strict guard options through RoutingBackend to the real managed
GuardedQwen lifecycle. Ordinary launches retain their prior options. No installed
Windows source, launcher, catalog, profile, or provider configuration was changed.

The same admission marker, queue/authentication, suspended ownership, watchdog,
error/paging checks and retirement path remain in use. Benchmark mode restores
8GiB startup admission,1GiB GPU reserve and shared-growth checks, and adds a
60..3600-second configurable bound after readiness. Status and run plans record
the explicit benchmark policy. It cannot be selected through a chat payload or
bypass a quarantined marker.

Verification actually executed using the installed native D: Python:

- Managed-guard suite:17 tests passed, including harmless native suspended-child
  nested-Job retirement. No model, real GPU telemetry, or exhaustion was used.
- Routing, controller, existing allocation-guard and benchmark-analysis suites:
  77 tests passed. Existing stream, cancellation, auth and normal interactive
  behavior remain covered.
- After the final no-load metadata correction, the six changed behavior tests
  passed again. These exercised the real managed `work` → `run_guard` → `Policy`
  boundary with synthetic admission/GPU/live RAM/commit/shared/paging/event/
  telemetry faults, plus model scoping and routing. Only native process/Job,
  telemetry and HTTP effects were injected in those fault cases.
- The actual installed vision profile, loader hashes, model verification receipt
  and matched projector passed `--check-benchmark`, with no controller/model
  spawn. The output includes:

```json
{
  "status": "benchmark_configuration_verified_no_load",
  "spawn_attempted": false,
  "state": "not_started",
  "text_only": false,
  "startup_admission_bytes": 8589934592,
  "dedicated_vram_reserve_bytes": 1073741824,
  "action_timeout": 900,
  "extra_startup_reserve": true,
  "require_dedicated_vram_reserve": true,
  "limit_shared_gpu_growth": true
}
```

The native private receipt records the full no-load plan, six source hashes,
final focused test result, and eight managed fixture cleanup paths/bytes:
`D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_220518_683569_cybertiel-benchmark-guard-no-load.json`.
Its managed fixtures removed101,776 reproducible bytes and verified those paths
absent. Routing fixtures also closed their TemporaryDirectory contexts.

The broader repository check passed70 Python syntax checks and21 PowerShell
parses, but failed on17 pre-existing documentation links into the former
`../strata` checkout. Those unrelated links were not rewritten. This is not a
clean whole-repository check or a live runtime/performance acceptance claim.

The [runbook](../../operations/cybertiel-benchmark.md) gives the verified no-load
command and a later foreground launch using the existing protected key in memory.
It explicitly avoids silently reusing a normal/background controller, replacing
live paths, or relying on stale launcher ownership receipts. Source preparation
and CPU qualification are complete for this step. Native inference, stricter
resource admission, sustained lifecycle and Doom results remain unverified; the
two-wake Toshiba blocker remains unchanged.

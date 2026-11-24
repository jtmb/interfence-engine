# Sparse page-offset backing qualifies full rotation - 2026-11-11

> Follow-up: [opt-in pre-prepare pressure boundary](2026-11-11-request-pressure-boundary.md)
> compiles native server source and passes real queue/reader/loopback HTTP tests
> with a simulated model adapter. Actual post-submission failure/abort, whole-model
> and sustained-inference gates remain unqualified; production is unchanged.

## Outcome

The bounded backing candidate resolves the **observed sparse distant-growth
allocation-object failure** in the complete native metadata fixture. Dense and
sparse each pass1,306,624 numeric references at the unchanged0.002 tolerance,
598,400 exact packed bytes and the204,176-byte canonical clear/restore round-trip.
Actual padded read spans256 /65024 /256 all execute. Maximum error remains
0.00156599283, identical to the preceding dense correction.

Sparse peaks at60 owned Vulkan memory objects and returns to zero on exact buffer
retirement. This is **not** full-model or HTTP qualification. Strict zero-observer
memory isolation still fails, and material live-model savings plus sustained
correct inference without ejections remain unproven. Production and the replaced
paused goal are unchanged. No user decision or manual step blocks further work.

## Change and limits

Previously every new sparse page required a separate `VkDeviceMemory`. The new
pure planner groups sorted missing pages into **exact-sized allocations of at most
16MiB**, then binds each virtual page to its page-aligned offset in that object.
Disjoint virtual pages can share an allocation. There is no extra unused backing,
live-page migration, shrink, cache precision change or context reduction.

Adjacent **new** page ranges are zeroed after successful bind synchronization;
existing live pages never enter those zero ranges. Coverage is published only
after all binds/zeros succeed. Unknown mutation outcomes retain every successfully
allocated object/byte and poison the owner until retirement. A poisoned owner now
also refuses clear, not just retry. The ordinary allocator is unchanged.

The existing device mutex serializes a sparse-owned object ledger across handles
and cache buffers. Admission requires the planned additional objects to fit:

```text
sparse_owned_object_limit = min(256, advertised maxMemoryAllocationCount / 4)
```

The observed device advertises4096, so this candidate's sparse-owned cap is256.
That advertisement is **not the measured count/ceiling of the preceding failure**;
the old failure's effective object count remains unknown. The ledger does not
count other native/driver allocations or guarantee capacity for them. Native
allocation errors remain possible and retain the same poison/retirement policy.

The v1 aggregate256MiB and separately gated v2 aggregate<=2GiB limits remain;
each buffer is still<=256MiB. Per-transaction4096-page/256MiB bounds, full-capacity
admission plus256MiB workspace,2GiB host and1GiB GPU cushions,200MB emergencies,
telemetry/hardware/ownership checks and180s bound are unchanged. No shader math,
profile, placement, MTP, sampling, driver or workload setting changed.

Allocations pack each transaction's new pages, not a permanent spare-capacity
pool. Many tiny growth transactions can still reach the explicit object cap and
be refused. This candidate does not promise arbitrary fragmentation or universal
full-context fit. Whole occupied capacity eventually requires full backing;
weights are unaffected. Safe request-level refusal is still a separate gate.

## Admission, preservation and partial-failure fixture

The separate fault fixture uses the existing bounded F32 sparse GGML probe. A
dedicated manifest/flag is required; the runner clears inherited fault selection
for both rotation qualification runs. Test policy can only tighten the effective
object cap, never raise the normal cap.

Observed results:

- Initial64KiB live page plus growth to exactly36MiB uses four objects total,
  not576. Every original marker and newly backed zero is verified by native reads.
- Overlapping coverage adds no objects/backing. Disjoint growth binds a new page
  at its correct offset and verifies zeros.
- Lowered object-budget refusal and pre-allocation cancellation preserve the
  complete object/backing/coverage ledger. A subsequent clean owner grows.
- Three separately injected failures exercise partial allocation, completed-bind
  exception and partial-zero exception. All retain allocated objects/bytes, keep
  published live coverage unchanged and refuse retry, policy reset and clear.
- Exact buffer retirement restores the shared ledger after every case, including
  while another sparse buffer remains live; final aggregate count is zero.

These are controlled boundary exceptions, **not driver-generated unknown partial
binds**, GPU preemption, whole-request atomicity or HTTP cancellation acceptance.
The fault fixture then passes the existing indexed-write/gather/F32 matmul/zero/
preservation protocol and retires its Job. Its startup carries fault-test observer
movement and is not used as a clean paired memory measurement.

Pure native CPU assertions also test page-offset packing, ordered unique pages,
invalid/overflowing layouts, exact16MiB chunks, full4096-page transaction packing,
device-derived object admission and zero ranges excluding live pages.

## Complete native rotation pair

Both adapters preserve1,568,669,696 bytes virtual capacity and pass the same five
reference phases, including the actual65024-row distant prefix. Complete output
hash14156469189436595368 and canonical state hash18017419518803767483 match between
adapters and after native clear/restore/re-save. All5 dense and7 sparse request
owners synchronize and retire; sparse cancellation/additive128GiB reserve refusal
checks remain intact. They are pre-submit tests, not HTTP/in-flight abort tests.

Sparse backing and object ledger:

| Point | Backed bytes | Sparse-owned memory objects |
| --- | ---: | ---: |
| Create | 0 | 0 |
| Initial256-row padded read | 4,325,376 | 8 |
| Distant65024-row padded read | 778,567,680 | 60 |
| Clear/restore/recheck | 778,567,680 | 60 |
| Exact buffer retirement | 0 | 0 |

The ledger reconciles all16 growth events and eight buffer retirements. Allocated
and retired backing totals agree exactly. The779MB backing is large despite only
17 populated cells because the native padded prefix must be covered. Restore does
not shrink backing. The unused capacity avoided is a metadata backing fact, **not
a qualified live-model or exact host-commit reduction**.

There are28 complete rotation-pair censuses. Host commit limit54,607,749,120 is
unchanged. However, dense create has+4,096 observer-private bytes and sparse write
has+106,496. The original strict analyzer still refuses:

```text
Host limit/observer changed at measured endpoint
```

The separately supported non-isolated native report explicitly keeps
`zero_observer_measurement_gate_passed=false` and
`exact_host_attribution_qualified=false`. This is not a waiver, silent rerun or
claimed strict memory result. Original failed pair, prior observer contamination
and all arithmetic/build failures remain preserved.

## Evidence and next mandatory gates

Private root: `D:\Codex\strata\model-setup\2026-11-11-sparse-backing-v1`.

- `declaration.json`, current isolated **`build-receipt.json`**: bounded candidate,
  unpromoted, with all diagnostics/fault injection disabled for rotation checks.
- `failure-fixture-manifest.json`, `sparse-backing-faults-v1/result.json`: separate
  guarded fault/F32 test, not clean memory acceptance.
- `rotation-backing-{dense,sparse}-v1/result.json`: complete native lifecycle pair.
- `native-rotation-comparison.json`, `strict-memory-pair-refusal.json`: native
  qualification and preserved strict memory refusal.
- `sparse-object-ledger.json`: exact bounded object admission/retirement evidence.
- `before-*`: predecessor source/DLL/probe evidence, not duplicated build/cache
  snapshots. The previous failed sparse growth/result is unchanged.

Next implement and qualify **state-preserving request-scoped pressure/abort
ownership at the real HTTP boundary** and full hybrid/recurrent/MTP context
integration. The inspected existing negative-compute path clears processing prompt
state and throws; abort2 remains TODO. Do not route sparse admission refusal there
and call it backpressure. Require material guarded live-model savings and sustained
correct inference before claiming ejection prevention or activating production.

## Final verification

362 CPU tests pass, with one deliberate ownership skip (363 scheduled).
Repository checks pass182 Python syntax files /20 skills /22 PowerShell files;
native pure planner assertions pass separately. All214 protected hashes and25
deployed modules match. The current source equals only the declared sparse
changes, with attention/quantizer shaders and llama DLL unchanged from the prior
dense correction. Predecessor DLL/source, original failed growth and all earlier
evidence are preserved.

The auxiliary fault Job and both complete rotation Jobs positively retired;
their exact PIDs are absent. There are37 complete censuses including the auxiliary
fixture, not37 clean paired memory measurements. Final native inspection is
idle/unloaded with no private listener. Replaced goal ID/objective/status/budget
and the original model-failure report are unchanged. Two empty owned scratch
directories were removed; reusable builds and unique evidence remain.

Append-only `final-verification.json` records native qualification separately from
the failed strict memory-isolation and still-open HTTP/whole-model/live-savings/
sustained-inference gates. No commit, push, publication, CI, model load or
production activation occurred.

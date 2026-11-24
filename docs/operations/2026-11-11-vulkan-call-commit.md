# Vulkan call-level commitment — 2026-11-11

> **Causal correction:** [paired host-commit and quiet observations](2026-11-11-host-commit-delayed-release.md)
> show release before the flush command and without another owned Vulkan call.
> The coarse apparent saving below is **not qualified as caused by the flush**.
> Longer baseline GGML observation also finds delayed private-charge reductions;
> one-second observations do not prove permanent retention. Directv4 /GGMLv8 remain
> isolated and unpromoted; original measurement receipts are unchanged.

## Outcome

The128MiB private charge is introduced by **`vkAllocateMemory`**, not buffer
creation, binding, tensor copies or most mapping overhead. This is now measured
without GGML, a model, inference graph or large CPU arrays, with actual native
memory-type flags exposed. It occurs with genuinely non-CPU-visible device-local
memory as well as ReBAR-visible device-local memory. Neither disabling buffer
device addresses nor enabling pageable device-local memory materially reduced it.

Coarse endpoints around a tiny post-free buffer create/destroy showed
**134,475,776-byte** private decreases in two direct-driver tests. They did not
establish that the call caused release (see correction above). Adding that opt-in
to GGML showed no material decrease **within the original one-second window**.
Neither observation qualifies a treatment. No new
model load, controller restart, profile/catalog change or native promotion occurred.
**Sustained correct inference and overall ejection prevention remain unresolved.**

## Bounded method and ownership

`vulkan_allocation_probe.cpp` calls the installed Vulkan loader/driver directly.
The owned standalone build reuses the already extracted headers/import library;
no installer, driver change, download or global configuration is involved.

The runner discovers the physical adapter through existing native telemetry,
requires an unambiguous native name match, and records driver/device IDs, available
memory types and effective selected flags. There are no model-name branches or
fixed inventory limits. Unsupported types/features are explicit refusals rather
than silent substitutions. Each run allocates only one128MiB resource at a time,
plus tiny transfer readback. Conservative admission still reserves the existing
2GiB RAM/commit cushion plus256MiB and1GiB GPU cushion plus256MiB;200MB emergencies,
hardware/event/telemetry checks and exact owned-Job retirement remain.

Phases separate buffer creation, memory allocation, binding, explicit map/unmap
where legal, GPU fill/copy endpoint checks, release, a delayed snapshot, reuse and
synthetic device destruction. Device-only tests forbid HostVisible in the actual
selected type. No shader compilation, model data, KV, graph reset or other process
memory manipulation occurs. The two endpoint transfer checks per run are **not**
full-buffer hashes, model numerical quality or sustained inference acceptance.

Six direct runs captured90 complete region/charge censuses and12 successful GPU
endpoint checks. Five runs have positively observed empty-Job retirement. The
first exited0 and completed all measurement phases, but its immediate final Job
count was not zero before close. Its lifecycle witness remains **incomplete**;
it is not relabeled a full pass. The harness now retires/waits on the retained
exact Job even after native process exit; later five runs verified zero. A
follow-up confirms that first exact PID is gone, not retroactive empty-Job proof.

Most initial direct runs were November10 Toronto; the explicit deferred-flush
runs and updated GGML fixture were November11 Toronto. Their original labels and
timestamps remain unchanged in the existing dated attribution receipt directory.

## Per-call result

| Variant | Actual type/flags | Private charge added by allocation | Added by binding | Added by mapping |
| --- | --- | ---: | ---: | ---: |
| Device-local, addresses on | type0 /0x1 | 134,483,968 | 0 | Not supported |
| Host-visible, addresses on | type2 /0x7 | 134,479,872 | 0 | 94,208 |
| Device-local, addresses off | type0 /0x1 | 134,479,872 | 0 | Not supported |
| Device-local, pageable on | type0 /0x1 | 134,479,872 | 0 | Not supported |

Types/indices are observations of this driver, not generic selection rules.
Both device-local variants use the same device heap;0x7 additionally includes
HostVisible/HostCoherent. The allocation requirement is exactly134,217,728 bytes.
The census finds the matching private committed region before binding or mapping.
GPU commitment and process PrivateUsage may overlap; do not sum them.

The pageable test confirmed actual `pageableDeviceLocalMemory` and required
`memoryPriority` support, enabled both extensions/features and used priority0.5.
Its unchanged charge rejects it as a demonstrated commit-footprint treatment.
This does **not** prove the extension cannot help GPU residency in another workload;
it was not a pressure/paging or real-inference acceptance test. The
[extension specification](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_pageable_device_local_memory.html)
describes transparent device/host paging, not a promise of lower host commitment.

## Deferred-free experiment: coarse endpoint differences, not causal savings

After `vkFreeMemory`, GPU commitment fell but process private commitment stayed
high through a1s observation. A later snapshot after `vkCreateBuffer` showed lower
charge; later paired/quiet evidence invalidates attributing that drop to the call.
The experimental operation creates/destroys an unbound256-byte buffer **without
`vkAllocateMemory`**, only after the owned resource has been quiescently freed.

| Direct experiment | Private delta at earlier snapshot | Later snapshot | Endpoint difference (not causal saving) |
| --- | ---: | ---: | ---: |
| Device-local | 136,937,472 | 2,461,696 | 134,475,776 |
| Host-visible | 136,933,376 | 2,457,600 | 134,475,776 |

GPU commitment stayed at12,636,160 bytes across each flush. Same-device allocation
reuse and independent GPU transfer checks subsequently passed. These observations
concern already-freed backing; they neither free live weights/KV nor reduce a live
allocation's initial commitment. Destroying the synthetic device also eventually
returned most private charge, but device teardown is **not a live-model repair**.

The isolated native workspace candidate then received an opt-in
`STRATA_VK_WORKSPACE_FLUSH_DEFERRED=1` progress call, after exclusive synchronized
scratch/staging release under the device mutex. It allocates no device memory,
does not touch persistent tensors and reports attempted/completed status. No
ordinary runtime enables it. Version6 native build and policy assertions passed.

Three padded-matrix rounds again released/rebuilt21,505,024 /53,478,400 /
53,478,400 bytes. All persistent input bytes and full output hashes stayed
identical, and192 independent CPU reference checks passed. Native events confirm
the flush completed each time. Yet immediate private charge fell by **zero**;
after1s the changes were0 /0 /4,096 bytes. This fails the commitment-benefit gate
for that GGML path. The candidate remains unpromoted, and another full-model load
is not justified by the direct-driver result alone.

## Verification and remaining boundary

- Current CPU suite: **276 passes /one deliberate ownership skip (277 scheduled)**.
  These include seven direct-protocol tests and the opt-in native-hook check;
  no GPU/model initialization is part of this suite. The historical28 frozen
  declaration refusals remain unchanged.
- The direct binary/source and native candidate use new immutable versioned build
  receipts. Current direct fixture: `direct-build-v3.json`; current isolated GGML
  candidate: `build-deferred-flush-v6-receipt.json`. Previous binaries/headers and
  manifests are retained; old manifests are not rewritten to match new binaries.
- The production25-file recovery deployment and original commit-stop report remain
  in place. No modified engine serves ordinary clients. User workloads, settings,
  emergency limits and the replacement goal remain untouched.
- Final repository check:131 Python syntax files /20 skills /22 PowerShell files
  pass. All214 protected hashes and all25 deployed module hashes match. All six
  exact direct-probe PIDs are absent, with the first Job-witness limitation still
  explicit; the GGML fixture's Job retirement is verified. Final controller is
  idle/unloaded with no private backend listener, and the replacement goal's
  ID/objective/status/budget remain unchanged. CPU fixture outputs are verified
  absent; reusable small builds remain in their declared original stages.

Next isolate the legal native lifecycle differences before another treatment:
GGML keeps HostVisible allocations mapped and frees memory before destroying its
buffer; the direct fixture explicitly unmaps and destroys the buffer before
freeing memory. The
[Vulkan specification](https://docs.vulkan.org/refpages/latest/refpages/source/vkFreeMemory.html)
permits freeing mapped/bound memory once device use completes and implicitly
unmaps it. Therefore this difference is **not proof of an invalid native API use**
or the cause of the retention. It needs its own controlled comparison, not a blind
production edit. A useful real treatment must materially reduce live commitment
or release meaningful owned backing and then pass sustained correct guarded
inference. No such real-work acceptance is claimed here.

Private call-level evidence and read-only reproducer:
`D:\Codex\strata\model-setup\2026-11-10-commit-attribution-v1\direct-vulkan-v1`.
`direct-comparison.json` preserves every phase hash and the first lifecycle gap.
GGML treatment receipt:
`D:\Codex\strata\model-setup\2026-11-10-native-workspace-v1\synthetic-vulkan-deferred-v6.result.json`.

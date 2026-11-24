# Mapping and descriptor lifecycle — 2026-11-11

> **Timing correction:** [paired host counters and longer quiet observations](2026-11-11-host-commit-delayed-release.md)
> supersede causal attribution to the flush and any inference of permanent GGML
> retention from one-second checks. The values below remain original endpoint
> observations; no native treatment is promoted. Current isolated GGML manifestv8
> is measurement-only, not the older descriptorv7 acceptance result.

## Decision

**Neither mapping/free order nor retiring descriptor sets qualified a commitment
repair.** No new full-model load, sustained-inference run, controller restart or
ordinary runtime/profile/native-engine change was performed. The experimental
native candidate remains unpromoted. Ejection prevention is still unresolved.

This stage closes two specific leads from the
[call-level investigation](2026-11-11-vulkan-call-commit.md); it does not repeat a
failed whole-model allocation or relabel the earlier raw-driver endpoint drop as a GGML
fix. Precision, context, KV/MTP, placement, sampling, threads, emergency limits,
credentials, user workloads and the replaced goal remain unchanged.

## Controlled mapping/free matrix

The direct fixture now holds the same128MiB, actual HostVisible/HostCoherent/
DeviceLocal allocation mapped from **before binding through GPU work**. It never
accesses the mapping concurrently with the GPU. Both first allocation and reuse
are verified. The only varied dimensions are explicit versus implicit unmapping,
and destroying the buffer before versus after freeing its memory.

A pure callback-order policy is independently checked by eight native CPU traces;
the runner also verifies observed mapping/order metadata, not just requested flags.
Each legal variant uses a fresh guarded admission with the same conservative
2GiB RAM/commit plus256MiB cushion and unchanged200MB emergencies. No fallback
memory type, hidden model setting or unrelated process control is allowed.

| Mapped allocation retirement | Private allocation delta | Endpoint decrease at free /1s later | Later endpoint decrease (not caused-by-flush proof) |
| --- | ---: | --- | ---: |
| Explicit unmap, destroy buffer first | 134,479,872 | 0 /0 | 134,479,872 |
| Implicit unmap, destroy buffer first | 134,479,872 | 0 /0 | 134,475,776 |
| Explicit unmap, free memory first | 134,479,872 | 0 /0 | 134,475,776 |
| Implicit unmap, free memory first | 134,483,968 | 0 /0 | 134,479,872 |

The last row matches GGML's persistent-map/free-before-buffer-destroy lifecycle.
All four show the same material retention/release behavior; differences are at
page-scale. No order-specific benefit was established; later quiet measurements
also show that a timing-independent raw/GGML discrepancy was not established by
these endpoints. No native destructor order was changed
in response. The Vulkan specification permits implicit unmapping/freeing memory
still bound to an unused resource; this was never proof of an invalid API use.

Four new direct runs captured68 complete phase censuses, passed eight GPU transfer
endpoint checks and positively retired all four exact owned Jobs. The earlier
first-run Job-witness gap remains historical and unchanged; it is not one of these
four verified runs. Small endpoint checks are not full-model quality or full-data
hash acceptance.

## Descriptor-reference hypothesis and actual treatment

Read-only source inspection found that ordinary graph cleanup resets command
pools, graph references and descriptor indices, but retains Vulkan descriptor
pools/sets. Clearing the workspace adapter's CPU binding cache does not itself
clear native descriptor contents. Their private-backing contribution was unknown,
so the isolated candidate gained an explicit opt-in test:

1. Synchronize this owned context and complete graph cleanup.
2. Require expired compute/transfer contexts, no submission pending, zero descriptor
   indices/requirements, and empty graph context collections.
3. Under the existing device mutex, release only exclusively owned rebuildable
   scratch/staging; persistent tensors remain intact.
4. With `STRATA_VK_WORKSPACE_RESET_DESCRIPTORS=1`, reset only that context's
   descriptor pools, retaining pool objects/layouts/fences/device. Clear invalid
   set/binding bookkeeping so the normal allocator recreates sets next graph.

This is not `ggml_vk_cleanup`, device teardown, a memory decommit into driver-owned
regions or an ordinary-client feature. Default behavior is unchanged. Reset
failures are not reported as successful reclamation. Three descriptor sets were
observed retired per trim, with successful native reset evidence in every round.

Two separate candidatev7 treatments were measured: descriptor retirement alone,
then descriptor retirement followed by the previously tested deferred-free hint.
The combined stage was separately declared after both isolated controls lacked
benefit; no blind configuration sweep or production change occurred.

| Treatment | Exact workspace released in three rounds | Immediate private savings | Savings after1s |
| --- | --- | --- | --- |
| Descriptor retirement | 21,505,024 /53,478,400 /53,478,400 | 0 /0 /0 | 0 /0 /4,096 |
| Descriptor retirement + progress hint | 21,505,024 /53,478,400 /53,478,400 | 0 /0 /0 | 0 /0 /4,096 |

Both treatments rebuilt correctly, preserved persistent input bytes and identical
full output hashes, and passed192 independent CPU references each (**384 total**).
Both exact synthetic Jobs retired. These establish bounded mechanism/data
preservation, **not meaningful private-commit reclamation or ejection prevention**.
No full-model activation or sustained acceptance is justified by them.

## Verification and preserved evidence

- Current full CPU suite: **279 passes /one deliberate ownership skip (280
  scheduled)**, including nine direct-protocol tests and descriptor safety-hook
  checks. This suite never initializes a GPU/model. The eight separately compiled
  pure native order traces also pass. Historical28 declaration refusals remain.
- New immutable direct manifest: `direct-build-v4.json`; new isolated GGML
  manifest: `build-descriptor-retirement-v7-receipt.json`. Earlier source/binaries/
  manifests and every failed or incomplete receipt remain retained.
- Production still uses the original25-file recovery-accounting deployment, not
  these experimental headers/DLLs. The original commit-stop witness is not cleared
  by a restart. No model/goal/project replay, setting reduction, workload closure,
  driver/pagefile change, commit, push, publication or CI occurred.
- Final repository checks pass131 Python syntax files /20 skills /22 PowerShell
  files. All214 protected hashes and25 deployed module hashes match. The original
  failure report remains unchanged. Final native status is idle/unloaded with no
  private backend listener; the replacement goal ID/objective/status/budget are
  unchanged. CPU fixture outputs are verified absent and the reusable small
  native builds remain in their original declared stages.

Direct matrix evidence:
`D:\Codex\strata\model-setup\2026-11-10-commit-attribution-v1\direct-vulkan-v1\lifecycle-comparison.json`.
Each `lifecycle-*` result retains its full census files. Descriptor receipts:
`D:\Codex\strata\model-setup\2026-11-10-native-workspace-v1\synthetic-vulkan-descriptors-v7.result.json`
and `synthetic-vulkan-descriptors-flush-v7.result.json`.

## Next measurement gate

Do not keep cycling these small cleanup variants or promote a raw-driver saving.
The real emergency is **system-wide committed bytes versus commit limit**;
process PrivateUsage, mapped GPU extents and GPU commitment can overlap and must
not be treated as independent host charges. Measure system-wide commit immediately
around controlled native calls alongside process/GPU readings, then attribute
meaningful GGML allocation classes. A new treatment must demonstrably improve
the limiting host resource while preserving data/settings before spending another
changed full-model load and sustained correct guarded-inference validation.

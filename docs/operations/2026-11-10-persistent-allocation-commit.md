# Persistent allocation commitment — 2026-11-10

## Outcome

**Allocation-backed private commitment is measured, but the memory/ejection repair
is not complete.** Three small original-backend probes completed allocation,
endpoint verification, free, delayed observation and reuse. Requesting device-only
memory did **not** materially reduce private commitment. No ineffective toggle,
native candidate or new profile was activated for ordinary inference.

The installed controller remains the original25-file
`D:\Codex\strata\runtime\recovery-accounting-2026-11-10` deployment. Its emergency
limits, model precision/context/KV/MTP/placement/sampling/threads, saved settings,
credentials, other workloads and replacement goal are preserved. No sustained
correct-inference or universal no-ejection result exists.

## Original failure and observer correction

The earlier attribution attempt on the original model reached ready in25.296s,
then stopped on **4,354,048 bytes of commit headroom**, below the unchanged
200,000,000-byte floor. Backend/action/telemetry retirement was confirmed; no
inference completed. Preserve report SHA256:
`aa4586dc1007e6bbf85d8f5a3d87d71871cdcae18a917dfab1a9c3a51b3b84ef`.

The observer searched for admission markers directly under the runtime root, but
managed markers live beside the advertised guard run's parent. It therefore
captured **no real-model region census**. `measure_model_commit.py` now discovers
that owned parent from the guard report, checks containment/model/process identity
and has a regression test. The original harness result and the actual subsequent
guard failure are separately reconciled; neither is overwritten. The unchanged
whole-model allocation was not retried after that failure.

## Read-only census

`scripts/runtime/windows_memory_census.py` opens a verified PID/creation-time/exe/
argv identity using QUERY_INFORMATION/VM_READ only. It enumerates metadata with
`VirtualQueryEx` and queries per-allocation private/COW `CommitSize` through
`QueryVirtualMemoryInformation`. It does not read pages, change protection,
decommit memory, trim working sets or control another process. Scan region/time
bounds are explicit. Unknown/incomplete queries remain unknown, not zero.

Mapped committed **virtual extent** is not private charge. A controlled Windows
child verifies32MiB reserved /8MiB private commitment /16MiB read-only file view
with zero mapped private charge; both synthetic data hashes remain unchanged.
PID-scoped Windows GPU gauges are recorded separately: GPU Total Committed and
process PrivateUsage may overlap and must **not be added** as independent charges.

## Completed persistent-buffer comparison

The standalone fixture links existing compatible GGML import libraries and loads
the unchanged original DLLs. It has no model/server and allocates at most two
128MiB buffers, tagged WEIGHTS and COMPUTE. It zero-fills through the backend,
writes explicit endpoint sentinels, checks them before/after release of the other
buffer and after reuse, then retires its exact owned Job. These are endpoint
data checks, not full-model/numeric or full-buffer hash acceptance.

Admission retains **2GiB RAM/commit cushion plus the256MiB payload**, and1GiB free
GPU cushion plus payload. The earlier1GiB-payload attempt was refused before spawn;
only synthetic payload was reduced. The200MB emergencies and user workloads were
not changed. Every completed native stage used a fresh live admission sample.

### PrivateUsage above each process's own baseline

| Phase | Reviewed ReBAR request | Device-only request |
| --- | ---: | ---: |
| Baseline | 0 | 0 |
| One128MiB buffer initialized | 136,654,848 | 136,667,136 |
| Two128MiB buffers initialized | 271,138,816 | 271,212,544 |
| Compute buffer freed | 271,323,136 | 271,327,232 |
| Both buffers freed | 136,888,320 | 136,966,144 |
| Both freed, delayed observation | 136,888,320 | 136,966,144 |
| One128MiB buffer allocated again | 136,904,704 | 136,966,144 |

For both requests, the census found exactly one/two **134,217,728-byte private
committed allocations** as one/two native buffers were created. Their protection
was0x404 (read/write plus write-combine). One such region remained after all frees,
including a delayed sample, and subsequent allocation reused the retained charge.
Freeing both native buffers reduced GPU Total Committed from about282MB to12.5MB,
but did not return process PrivateUsage to its35.4–35.5MB baseline. This is evidence
of reusable retained backing, **not** proof of a driver leak or permission to
externally decommit that region.

The requested comparison was `GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM=1` only in the
device-only synthetic child. It did not improve commitment: the two-buffer
baseline-relative private delta was73,728 bytes **higher**, not268MB lower.
The original DLLs do not expose the selected memory-type flags in this fixture;
the labels identify requested allocation policy, not independently confirmed
effective native memory types. No claim of driver cause is based on the label alone.

### Separate allocation from initialization

A separately versioned fixture splits native buffer allocation/binding from
zero-fill and endpoint writes. In its completed ReBAR-request run:

| Phase | PrivateUsage | Increase above baseline |
| --- | ---: | ---: |
| Baseline | 35,495,936 | 0 |
| First buffer allocated, untouched | 169,979,904 | 134,483,968 |
| First buffer initialized | 172,150,784 | 136,654,848 |
| Second buffer allocated, untouched | 306,630,656 | 271,134,720 |
| Second buffer initialized | 306,728,960 | 271,233,024 |

The exact128MiB private region already exists **before tensor data is written**.
This rules out the fixture's tensor-copy/zero-fill as the source of the dominant
per-buffer charge. It localizes the charge to the original backend's allocation/
binding path, but does not yet distinguish its individual Vulkan calls or driver
host allocations. No GGUF, large CPU tensor array or inference graph was present.

All27 completed phase censuses are complete, with zero unknown allocation-charge
queries and valid PID-scoped GPU counters. Samples are sequential/non-atomic;
the conclusions concern these explicit small allocations, not a full19GB model
census, occupied128K behavior or host-capacity guarantee.

## Preserved failures and fixes

- Original1GiB synthetic payload: admission refused before process spawn.
- Original128MiB-unit probe: three valid phase censuses, then a nonzero clear
  assumption failed its endpoint check; no free/reuse result existed. Vulkan's
  buffer-wide fill used a32-bit value, not the byte pattern assumed by the fixture.
  Original DLLs were not patched. Zero-fill plus explicit tensor endpoint writes
  corrected only the fixture; old source/binary/results remain retained.
- Parent EOF previously surfaced as `JSONDecodeError`; the runner now reports
  the expected phase, process exit, abort reason and bounded native stderr tail.
- New build manifests are append-only. `persistent-probe-build-v3.json` describes
  the completed combined comparison; `persistent-probe-build-v4.json` describes
  the current staged-initialization binary. Older manifests intentionally retain
  their old hashes; they must not be silently reused for a rebuilt executable.

## Verification and next evidence gate

Current CPU suite: **268 passes /one deliberate ownership skip (269 scheduled)**,
including nine census/harness/budget checks. This suite does not initialize the
GPU or start a model. The separate historical28 frozen-declaration refusals remain
unchanged. Native GPU probes are explicit separate measurements, not CPU-test
results, real-model acceptance or a deployed adaptation.

Final repository checks pass129 Python syntax files /20 skills /22 PowerShell
files. All214 protected hashes and all25 ordinary deployed module hashes match.
The original failure report is unchanged, all completed synthetic Jobs/processes
are retired, and final native status is unloaded/idle with no private listener.
The replacement goal ID/objective/status/budget are unchanged from preflight.
CPU fixture outputs are verified absent; the small standalone build/dependencies
remain in their original owned stage for the active allocation-path follow-up.

The earlier [workspace measurement](2026-11-10-native-workspace-measurement.md)
already excluded small retained scratch/staging as the dominant charge in its
real-model run. This new result narrows the next question to persistent native
allocation backing: isolate `vkAllocateMemory`, binding/mapping and effective
memory-type/feature selection in a bounded owned fixture. Demonstrate a material
commitment reduction and data preservation **before** another changed full-model
treatment or sustained guarded inference. Do not switch off CPU visibility,
repeatedly trim tiny scratch, decommit driver-owned regions, weaken emergencies or
replay the unchanged failed whole-model allocation to claim success.

Private evidence/reproducer:
`D:\Codex\strata\model-setup\2026-11-10-commit-attribution-v1`.
`persistent-allocation-comparison.json` links every completed phase census by hash;
`analyze_persistent_results.py` reproduces the read-only aggregation. Completed
labels: `persistent-v3-rebar`, `persistent-v3-device-only`,
`persistent-v4-staged-rebar`. All synthetic processes retired; no current-task
controller/catalog/profile/native DLL deployment or replacement-goal action was
performed. The original commit failure remains visible, not cleared by a restart.

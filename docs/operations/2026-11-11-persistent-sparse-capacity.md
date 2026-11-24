# Persistent allocation audit and sparse capacity — 2026-11-11

> Follow-up: [native F32 GGML cache range/zeroing/compute validation](2026-11-11-native-sparse-kv-ranges.md)
> now passes in the isolated candidate. It is an explicit single-stream prototype,
> not Q8 attention/full llama lifecycle integration or model activation.

## Outcome

**A bounded source-backed experiment reduced initial system-commit demand while
retaining virtual capacity and GPU placement. It is not yet a model treatment.**

For the same256MiB GPU buffer capacity, dense allocation added271,077,376 bytes
of system commit; sparse initial64MiB backing added67,108,864 bytes. The observed
paired allocation difference is **203,968,512 bytes**; exact backing avoided is
192MiB. The sparse buffer subsequently grew to its full original256MiB capacity
at the same device address. All initialized words were checked after each growth,
and the final full-data hash matched the dense reference. Both owned Jobs retired.

This is an allocation-time difference, not a delayed-free/flush claim. It is one
bounded dense/sparse comparison under preserved workloads, not a matched real-model
qualification or an isolated attribution of every system-counter byte. Ordinary
GGML has no sparse KV integration yet. **No new model load or sustained correct
inference occurred; overall ejection prevention remains unresolved.**

## Audit of the dominant persistent allocations

The original source and saved native log were inspected read-only. The log is
from the earlier two-correct-reply diagnostic, **not a new inference run**.

| Allocation announced by the saved native run | Rounded native size |
| --- | ---: |
| GPU model weights | 13,618.16MiB |
| Target attention K/V | 1,360.00MiB,131072 cells,10 layers,Q8_0 |
| MTP attention K/V | 136.00MiB,131072 cells,1 layer,Q8_0 |
| GPU recurrent state | 251.25MiB |
| Target compute, GPU /CPU | 200.00 /152.79MiB |
| MTP compute, GPU /CPU | 10.89 /8.77MiB |
| Vision model /compute, GPU | 860.98 /248.10MiB |

These are **allocation announcements, not per-class measured Windows charges**.
Repeated scheduler reservations are not added together, and mapped extents,
private commitment and GPU gauges are not independent charges. The corrected
observer still has no real-model region census from the original failed load.

Source findings in the unchanged original native tree:

- `llama-model.cpp:1910–2008` and `llama-model-loader.cpp:1709–1764`: CPU weights
  use the existing file-mapped path; GPU weights get native allocations/uploads.
  Reintroducing private CPU copies is not a solution.
- `common/speculative.cpp:2717–2760`: integrated MTP creates a draft **context
  against the target model**, rather than loading another complete weight model.
  The saved log confirms that branch. Separate target/NextN caches are not proof
  of duplicate interchangeable state; blindly sharing them could corrupt MTP.
- `llama-kv-cache.cpp:232–277` and `llama-memory.cpp:73–97`: cache tensors are sized
  for configured capacity, allocated through the selected buffer type and cleared
  in full at startup. Capacity is currently physical allocation, not merely a
  virtual maximum. This identifies an avoidable **unused-capacity backing** lead.
- `ggml-vulkan-buffers.cpp:53–195`: ordinary buffers allocate/bind their full
  requirements. There is no sparse-residency implementation in the original
  Vulkan backend. Device-only/pageable variants already failed footprint gates;
  they were not repeated.

`audit_persistent_allocations.py` reproduces the saved announcement extraction,
retaining unfamiliar backend/kind names and repeated records. It reports maxima
as maxima, not invented aggregate live capacity. Source hashes and the original
saved-log SHA256 are preserved in the new private receipt root.

## Bounded persistent-backing treatment

The installed capability query reported `sparseBinding=true`,
`sparseResidencyBuffer=true`, buffer-device-address support and strict nonresident
behavior on the exact monitored adapter. No driver/SDK installation or global
configuration was performed. The probe independently checks support, queue flags
and unambiguous adapter identity; unsupported combinations fail explicitly.

`sparse_capacity_probe.cpp` uses an isolated synthetic device, not the production
engine. Both adapters retain256MiB logical capacity, storage/transfer/BDA usage
and actual memory type2 /flags0x7: DeviceLocal, HostVisible, HostCoherent. They use
the same4MiB readback allocation before the measured baseline. The only treatment
is dense full backing versus sparse backing added in64MiB units.

| Stage | Logical capacity | Backed GPU bytes | Paired system commit increase |
| --- | ---: | ---: | ---: |
| Dense initial allocation | 268,435,456 | 268,435,456 | 271,077,376 |
| Sparse initial allocation | 268,435,456 | 67,108,864 | 67,108,864 |
| Sparse first growth | 268,435,456 | 134,217,728 | 67,108,864 |
| Sparse second growth | 268,435,456 | 201,326,592 | 68,165,632 |
| Sparse final growth | 268,435,456 | 268,435,456 | 68,165,632 |

The initial private-charge increases were268,967,936 versus67,284,992 bytes
(201,682,944-byte difference). Observer-private deltas at allocation/growth calls
and explicit idle-control deltas were zero; recorded commit limits stayed
57,366,630,400 bytes. Preserved workloads still moved global counters during
longer data checks, including an82.61MB drop: those checks are **not** claimed as
additional owned savings. The exact192MiB backing difference and paired calls,
not whole-window net changes, support this bounded result.

GPU commands fill each newly backed block with a distinct known marker pattern.
Full GPU readback checks every32-bit word of all backed blocks after each growth,
so earlier initialized data must survive expansion. Four sparse checks cover
64/128/192/256MiB; dense checks the full256MiB. Both final hashes are
`15285067405581943683`. This is full verification of the synthetic marker data,
**not arbitrary KV semantics, attention-kernel correctness or real-model quality**.

No command touches an unbacked region. Bind/fill/copy operations use explicit
synchronization, transfer/host memory barriers and bounded fence waits. A pure
coverage policy refuses invalid capacity/alignment and never shrinks a live
prefix. The runner checks capacity, effective flags, address-preserving growth,
full-data verification and exact Job retirement. Missing evidence is an error.

## Safety and what is not implemented

Each explicit probe required2GiB RAM/commit plus260MiB payload, and1GiB GPU plus
260MiB. The ordinary200MB emergencies, hardware/event/telemetry policy,180s owned
deadline and controller-work priority remained. No coordinator build/test ran
concurrently with the paired allocation measurements. All workloads stayed open.

**Sparse savings disappear as the full capacity is populated.** No live KV is
discarded, capacity lowered or model precision changed, but this does not promise
that full occupied128K will fit under arbitrary external pressure. The13.6GiB
weight allocation is also not reduced by this technique. Growth must be admitted
before a GPU submission; failure cannot become a silent context cap or an unsafe
unbacked read. This result justifies integration work, **not a live-model retry**.

Source inspection identifies necessary integration gates:

1. Enable/discover sparse features and a suitable queue through an explicit
   backend capability adapter, not model-name or inventory branches.
2. Give only eligible cache allocations an explicitly owned sparse buffer type;
   do not turn every weight/compute allocation into sparse memory globally.
3. Preserve all tensor offsets, capacity and BDA addresses. Bind ranges for every
   layer/stream and allocated KV cell before writes and attention reads.
   `cpy_k/cpy_v` use indexed `ggml_set_rows`, not a single global contiguous prefix.
4. Handle padded attention views, ring/sequence slots, state restore/copies and
   clearing. `llama_memory_bufs::emplace` currently clears the whole buffer; lazy
   backing must provide zero-on-first-binding without unbacked accesses.
5. Preserve synchronization and mapping semantics. Existing host-visible buffer
   read/write paths expect a contiguous mapped pointer; fragmented backing cannot
   be substituted without a tested adapter.
6. Prove native GGML cache writes/attention/full outputs, cancellation/error paths
   and pressure-admitted growth before changing a full-model allocation.
7. Only then declare and run sustained guarded correct inference with unchanged
   settings, while leaving the replaced goal paused and its completed work intact.

None of those engine hooks is claimed implemented by this standalone fixture.
No production source/profile/catalog/native binary changed, no model was loaded,
and no goal/credential/workload/pagefile/driver action occurred. The original
25-file recovery-accounting deployment remains ordinary routing; the earlier
nativev8 measurement candidate is also unchanged/unpromoted.

## Evidence

Private root: `D:\Codex\strata\model-setup\2026-11-11-persistent-capacity-v1`.
`saved-persistent-allocation-audit.json` links the saved log; `source-hashes.json`
pins the reviewed original source. `sparse-build.json` pins the standalone binary,
all source inputs and existing Vulkan loader/header/import inputs. Pure native
coverage-policy assertions passed without GPU/model execution.

The two explicit commands were `verify_sparse_capacity.py --mode dense|sparse
--output-dir <private-root> --run`. `capacity-dense/result.json` and
`capacity-sparse/result.json` retain all paired calls/censuses. The append-only
`capacity-comparison.json` links their hashes and preserves the limitations.
Original failures, prior source/manifest exceptions and protected data remain.

Final verification: **295 CPU passes /one deliberate ownership skip (296
scheduled)**; separate pure native coverage-policy assertions pass. Repository
checks pass137 Python syntax files /20 skills /22 PowerShell files. All214
protected hashes,25 deployed module hashes, original audited source/log pins and
the previous nativev8 runtime pins match. Both new Jobs retired, exact probe PIDs
are absent and20 complete phase censuses have no unknown allocation charges.
Final controller is idle/unloaded with no private backend listener. Replacement
goal ID/objective/status/budget and the original commit-stop report are unchanged.
CPU fixture outputs are verified absent; the small reusable sparse build remains
in its declared stage for native integration work. No broad cleanup occurred.

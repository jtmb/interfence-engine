# Native sparse KV range preparation — 2026-11-11

> Follow-up: [the Q8 dense attention gate failed](2026-11-11-sparse-q8-attention-gate.md),
> including materialized Q8/F32 GPU controls, while native CPU controls pass. The
> F32 evidence below is unchanged; it does not qualify Q8 attention or model use.

## Result

**Native GGML F32 cache compute and data preservation passed; full-model ejection
prevention is not established.** A corrected dense/sparse pair retained the same
256MiB logical cache capacity. Sparse coverage used192KiB initially and256KiB after
adding a distant row, with a stable device address. It preserved old data, verified
new-page zeroing, matched dense gather/matmul output hashes at both stages and
passed **192 independent matmul references** across both adapters.

| Observation | Dense | Sparse |
| --- | ---: | ---: |
| Logical cache capacity | 268,435,456 | 268,435,456 |
| Initial actual cache backing | 268,435,456 | 196,608 |
| Backing after distant-row growth | 268,435,456 | 262,144 |
| Initial creation system-commit delta | +274,739,200 | 0 |
| Initial range-preparation system-commit delta | 0 | −401,408 |
| Initial creation private-charge delta | +271,134,720 | 0 |
| Initial range-preparation private-charge delta | 0 | +3,010,560 |

The exact initial backing difference is268,238,848 bytes; paired process-private
deltas also support avoided allocation. Global commit includes preserved external
workloads: a negative sparse preparation delta is **not negative allocation cost**,
and every global byte is not attributed to the adapter. Sparse idle control also
moved−2,367,488 bytes. Recorded limits stayed54,607,749,120 bytes in this pair;
they differ from earlier-stage snapshots, without any pagefile change by this
coordinator. Private and GPU commitment are never added as independent charges.

Both successful Jobs retired;18 phase censuses are complete. Eight invalid byte-
range/index requests were refused. Each adapter verified49,152 zero-valued words
in the first page check and65,296 more zero-valued /240 preserved nonzero words
after growth. The hashes are for complete gathered/matmul **outputs**, not the
entire256MiB dense backing; all covered sparse pages were checked before writes.
This remains a small single-stream F32 test, not quantized attention or inference.

## Scope

The isolated Vulkan candidate now has an **explicit opt-in GGML cache adapter**,
not merely a raw Vulkan transfer probe. It does not change the ordinary allocation
path, register a model, alter saved settings or serve normal clients. Full llama
cache lifecycle integration and sustained model acceptance remain open.

The implementation separates logical cache capacity from backing at page/range
granularity. It is intentionally bounded to a256MiB fixture buffer and a single
serialized backend/stream. These are explicit safety/coverage limits, independent
of model inventory. They do not establish that the current full model works.

## Implemented mechanism

- `sparse_kv_ranges.hpp` computes missing pages from validated byte ranges and
  existing live pages. It refuses overflow/out-of-capacity accesses, deduplicates
  overlapping requests and retains disjoint ranges rather than backing all holes
  between them. Existing pages are never evicted or shrunk.
- `native_sparse_kv.hpp` runs **inside** the native Vulkan backend; no external
  reinterpretation of installed C++ objects is used. Private create/cover/stats/
  graph methods require `STRATA_VK_SPARSE_KV_FIXTURE=1` and supported physical sparse
  features/queue/BDA. Unsupported adapters fail explicitly.
- Sparse ranges allocate DeviceLocal, non-HostVisible memory on the same GPU.
  This keeps GPU placement while avoiding a fictitious contiguous CPU mapping
  across separate allocations. Native transfer I/O handles reads/writes. Ordinary
  dense/ReBAR allocation remains untouched; CPU visibility alone was already
  shown not to reduce allocation charge.
- Growth reads actual Windows RAM/commit headroom and requires2GiB plus the new
  payload before allocation. It uses the device mutex and queue submission locks,
  synchronizes binding, then **zeros only newly bound pages before graph use**.
  Empty full-buffer clear does not allocate unused capacity; clear of live pages
  zeros them, and future pages retain zero-on-first-backing semantics.
- A growth transaction is explicitly bounded by page count and256MiB. Unknown/
  partial binding or zeroing outcomes poison that cache owner: another growth
  attempt is refused until retirement, rather than reusing uncertain memory.
- Graph preparation examines indexed `SET_ROWS`/`GET_ROWS` accesses, reads only
  bounded concrete input indices, validates their types/ranges and backs the
  selected rows. Views used by matmul get conservative byte-span coverage. All
  declared ranges are validated before backing mutation, and growth completes
  before the graph is submitted.
- I64 write indices and I32/I64 preflight decoding are explicit. Computed indices,
  multiple cache streams and unimplemented shape/I/O variants are refused, not
  silently treated as covered.2D/copy interfaces cannot bypass the custom checks;
  unsupported routes remain unavailable in this fixture adapter.

The parent retains its conservative2GiB host /1GiB GPU cushion plus260MiB payload,
200MB emergencies, hardware/event/telemetry checks, exact Job ownership,180s bound
and priority for new controller work. No coordinator build/test is run alongside
host-attribution measurements.

Current full CPU suite: **298 passes /one deliberate ownership skip (299
scheduled)**. The pure native range-policy executable also passed; GPU compute
above is separate explicit evidence. Historical28 frozen-declaration refusals
remain unchanged, as does the original model commit-stop witness.

Repository checks pass139 Python syntax files /20 skills /22 PowerShell files.
All214 protected hashes and25 deployed module hashes match. Both successful probe
Jobs and the first failed fixture retired, with all exact PIDs absent. Final
controller is idle/unloaded with no private backend listener; replacement goal
ID/objective/status/budget are unchanged. The originalv8 rollback DLL/source and
pre-index-fix binaries match their respective old pins. CPU fixture outputs are
verified absent; only the reusable declared experimental build/evidence remain.
The runner's inherited `readback_bytes=4MiB` metadata is its conservative payload
reservation, not a measured native staging allocation in this GGML fixture.

## Native compute fixture and preserved first failure

`native_sparse_kv_probe.cpp` creates a256MiB logical F32 cache and uses distant
row indices, including the last row, to exercise disjoint coverage. It checks
new-page zeroing and old data before rewriting, then runs actual GGML indexed
cache writes, gather and a matmul over a cache view. Gather is compared bytewise
with input data; matmul is checked against independent binary-rational CPU sums.
Growth adds a distant row and must preserve existing cache data and BDA address.
Invalid byte ranges and negative write indices must be refused before compute.

The first **dense** reference aborted while building its gather graph: this GGML
version requires I32 `GET_ROWS` indices, but the initial fixture used I64 there.
No sparse computation ran in that attempt. Its failed result/stderr and positive
Job retirement remain unchanged. Version2 separates I64 cache-write and I32 gather
inputs and admits both integer formats in checked preflight. Old source/binaries
are retained; no failed run is relabeled successful.

## Remaining model-acceptance boundary

This prototype is not automatic full-model KV routing. It still needs quantized
Q8 cache write/read/attention checks, padded views, state save/restore, all clear/
copy paths, multi-context cancellation/error handling and high-level llama cache
allocator/access integration. The explicit256MiB fixture ceiling is not permission
to load a larger cache through an unreviewed route. Full occupied capacity also
requires full backing; this cannot guarantee fit under arbitrary external load.

The replaced goal remains paused, and no completed project work is replayed. No
model/context/KV precision/MTP/placement/thread/sampling setting is reduced, and
no user workload, driver, pagefile, credential, original runtime or emergency guard
is changed. A native synthetic pass can justify further integration, **not claim
ejection prevention or justify an unchanged failed full-model reload**.

Private evidence root:
`D:\Codex\strata\model-setup\2026-11-11-sparse-kv-native-v1`.
Current immutable build manifest: `sparse-build-v2.json`. The first manifest,
failed `ggml-kv-dense/result.json`, pre-index-fix source/binaries and original
v8 source/DLL/CMake backups remain. Ordinary runtime is still the25-file
`recovery-accounting-2026-11-10` deployment; the experimental native stage only
contains source/build changes, not production activation.

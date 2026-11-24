# Opt-in llama cache adapter and real-class qualification — 2026-11-11

> Follow-up: [real scheduler and full saved KV metadata footprint](2026-11-11-scheduler-cache-footprint.md)
> now pass native correctness and scoped-callback lifetime checks. Its strict
> zero-observer memory gate is unqualified; neither stage proves live-model
> savings, HTTP request integration or sustained ejection prevention.

## Outcome

**The real `llama_kv_cache` class now has an explicit buffer-adapter seam, and a
bounded dense/sparse pair passes actual cache allocation/access/state I/O.** This
goes beyond the earlier standalone tensor probe: it calls the native cache
constructor, generated-index setters, `cpy_k`/`cpy_v`, `get_k`/`get_v`,
`apply_ubatch`, `clear`, `state_write` and `state_read`.

The pair passes6,144 independent attention references at the original0.002
tolerance. Canonical4,900-byte cache state and complete attention output hashes
match between dense and sparse, including after clear/restore. Cancellation and
pressure refusal preserve the sparse cache's canonical state and backing, then
ordinary admitted growth succeeds.28 phase censuses are complete.

**This is not a loaded-model or complete llama-context integration result.** The
fixture uses a metadata-only two-layer object, no weights, no generation and no
model server. The full scheduler, real request cancellation, recurrent/MTP state,
attention rotations and larger cache footprints remain gates. No production
route/profile/controller/credential/user workload/replaced-goal action occurred.
Sustained correct inference without RAM/commit ejections is still unproven.

## Integration design

### Explicit high-level allocation; backend-specific implementation stays native

The private `llama_kv_cache` constructor accepts an optional internal
`llama_cache_buffer_adapter`. Its default is empty, preserving ordinary allocation.
The callback receives the requested buffer type, K/V types, stream count and
transposed-V flag. There is no model-name/family/inventory-count branch and no
environment-driven automatic model routing in the generic cache class.

The fixture explicitly selects the same physical GPU for both controls. Its
empty metadata model has no installed device map, so the callback supplies the
fixture's GPU allocation; this is not moving layers in a real model. The logged
pre-adapter device label is CPU, while the actual buffer is device-local Vulkan.
The fixture disables rotation only on this empty metadata object; no real model's
rotation, placement, quantization, context, MTP or sampling setting is changed.

Versioned backend discovery exposes sparse capabilities, an owned buffer-type
handle, lifetime-safe release and an additive growth/cancellation policy:

- ABI1;256MiB aggregate virtual bound per handle; one stream.
- Device sparse-binding/residency/queue/BDA/non-host-visible local-memory checks.
- Linear tensor I/O, zero clear and concrete-index graph coverage; existing
  unsupported computed-index/other I/O cases remain refused.
- Buffer-type destruction refuses while its buffers are live. The allocation
  wrapper retains the native device/buffer identity and never fakes a contiguous
  CPU mapping of sparse allocations.

The cache constructor still uses `llama_memory_bufs` and GGML's existing context
allocator/clear/RAII ownership. Backend-specific behavior is not duplicated in
llama or the application. No public `llama.h` API/profile/model default changes.

### Normal graph admission, not a special probe-only compute function

Previously only the standalone probe called sparse preparation. Normal Vulkan
graph submission now detects **sparse-owned buffers only**, validates the graph's
concrete row indices and read/write spans, admits/zeros missing pages and checks
cancellation before submission. Graphs without sparse buffers keep their existing
execution path. The graph is not rewritten to obtain a pass.

Per-buffer policy preserves the existing2GiB physical-RAM and commitment reserve
plus demanded pages. Extra reserve can only increase that requirement, with
overflow checks; it cannot reduce emergency thresholds. Unknown binding outcomes
still poison the owner against retry. This is allocation admission/backpressure
plumbing, not a live request-queue recovery policy or a promise to abort work
already executing on the GPU.

## Bounded native test

The synthetic metadata describes two cache-bearing layers,64-wide heads, two
query heads/one KV head,131072 cache cells, Q8_0 K/V and one non-transposed stream.
The full logical cache is34MiB in both modes. Native attention checks use four
queries,32 K/V rows and the same F16 masks with12–15 valid rows. Six weight-loading
methods and inference-graph construction on the metadata-only subclass explicitly
throw; no GGUF load, real model tensor or token generation is involved.

The pair executes:

1. Real cache allocation and empty initialization.
2. Real cache-generated host I64 indices; standard tensor-copy transfer to GPU
   leaves, checked value-for-value before Vulkan submission. This supplies the
   transfer normally performed by the full scheduler; it does **not** qualify
   that scheduler's allocation/lifetime behavior.
3. Indexed writes of16 cells through `cpy_k`/`cpy_v`, then attention through the
   cache's real layer views. Every populated Q8 row matches CPU packed bytes.
4. Sparse-only cancellation and additive128GiB-reserve pressure refusals for an
   attempted distant-cell write. Both return the expected status without growing
   backing or changing a canonical `state_write` snapshot. This is controlled
   fault injection, **not actual host-RAM exhaustion** or in-flight GPU abort.
5. Admitted write to cell65000 and preservation/reverification of existing rows.
6. Canonical `state_write`, clear, `state_read`, byte-identical canonical re-save
   and read-only attention/packed-row recomputation. Restore compacts the saved
   cells as the native format specifies; it is not falsely required to retain
   their original physical indices.
7. Exact owned release/retirement.

Each adapter passes3,072 attention references (two layers x512 xthree checks),
and the complete output hash remains12057666144063892691. Both canonical state
hashes are16867750829053161480;4,900 bytes, eight tensor-write callbacks and four
tensor-read callbacks. Sparse refusal checks total2. No tolerance, dtype or
resource floor was changed to pass.

## Capacity and measured host cost

| Observation | Dense | Sparse |
| --- | ---: | ---: |
| Logical cache capacity | 35,651,584 bytes | 35,651,584 bytes |
| Backing at creation | 35,651,584 bytes | 0 |
| Backing after initial writes | 35,651,584 bytes | 262,144 bytes |
| Backing after distant growth | 35,651,584 bytes | 524,288 bytes |
| Create system-commit delta | 45,068,288 bytes | 6,942,720 bytes |
| Create process-private delta | 44,838,912 bytes | 6,942,720 bytes |

The virtual address stays stable through growth/clear/restore. Host commit limit
stays54,607,749,120 bytes at every paired endpoint, with zero observer-private
delta. This is one normal-workload metadata fixture, **not material live-model
savings** or exact attribution of every global byte. An idle dense interval also
moved system commitment downward8.94MB with no private movement: retain that
outside-noise witness rather than attributing it to the adapter. Driver delayed
release remains possible; do not sum repeated deltas or add overlapping counters.
At full occupancy all backing is still needed; weights are unaffected.

## Failure preservation

- Build1 failed because `llama_model` is abstract and callback aliases were
  unqualified. The metadata-only subclass and qualified aliases correct only
  the fixture. Its failed source/log/manifest remain preserved.
- Build2 compiled the library but the standalone probe lacked `<string>` for
  `std::getline`. That source/log and the include-only correction remain.
- Dense version3 reached real allocation, then EOF at its first write. Source
  audit found host indices passed directly to a device-buffer Vulkan binding.
  The source/DLL/result remain failed. Version4 adds the verified standard
  host-to-device index transfer; no unchanged replay or sparse run was spent
  before addressing this fixture contract. The earlier EOF did not capture an
  exact native exception code and must not be embellished into one.

All failures retired their Jobs and remain failures; current acceptance is the
separately versioned dense/sparse version4 pair.

## Current artifacts and remaining gates

Private root: `D:\Codex\strata\model-setup\2026-11-11-llama-sparse-cache-v1`.
Current experimental manifest is **`build-receipt-v4.json`**. It describes changed
isolated Vulkan and llama DLLs, not production deployment. Results are
`llama-cache-{dense,sparse}-v4/result.json`; `real-cache-class-comparison.json`
pins the paired native/state/reference/census evidence. `before-llama.dll`,
`before-ggml-vulkan.dll`, original cache sources/CMake, failed build sources and
`failed-dense-v3-llama.dll` retain prior binaries/evidence. Previous attention/Q8
manifests are immutable and do not describe the new isolated DLLs.

Next qualify the real scheduler's host-input transfer, async ownership/cancellation
and pressure-result propagation; connect controls to the actual request owner.
Then qualify cache allocation/state behavior for the unchanged registered model's
larger layer/cache footprint, including recurrent and MTP contexts and rotation.
The current256MiB aggregate adapter gate is not silently lifted to fit a model.
Only afterward measure a separately declared guarded live-model treatment and
material resource savings, followed by sustained correct inference. Do not resume
the replaced goal, retry the unchanged failed allocation or weaken200MB emergencies.
Ordinary runtime stays `recovery-accounting-2026-11-10`; no model was loaded here.

## Final verification

**323 source CPU tests pass,one deliberate ownership skip (324 scheduled)**.
Repository checks pass155 Python syntax files /20 skills /22 PowerShell files.
All214 protected hashes and25 deployed module hashes match. Original native
runtime, corrected attention/previous llama DLL backups and all failed build/
dense-EOF witnesses are pinned and unchanged. The failed densev3 Job and both
passing version4 Jobs retired; exact PIDs are absent. Final controller is idle/
unloaded with no private backend listener. Replaced goal ID/objective/status/
budget and the original model commit-stop report remain unchanged.

Test scratch is verified absent and the two empty owned temporary directories
were removed. Reusable native builds and unique failure evidence remain in their
declared locations for scheduler/larger-cache qualification. No commit, push,
publication, CI or production activation occurred. Append-only
`final-verification.json` records these checks and the still-open model gates.

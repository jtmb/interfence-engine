# Real scheduler and complete saved KV footprint — 2026-11-11

> Follow-up: [the real native rotation gate fails exact packed Q8 bytes](2026-11-11-native-rotation-gate.md),
> despite exact captured rotation inputs and passing attention outputs so far.
> Native server source handling also blocks safe pressure/abort promotion. This
> earlier stored-space result remains valid only for its declared fixture.

## Result and limits

**The real GGML scheduler passes the saved target/draft KV geometry without
manual input copies.** The dense/sparse native pair passes1,081,344 attention
references at the unchanged0.002 tolerance, checks packed Q8 rows, and round-trips
204,176 bytes of canonical component cache state. Both preserve1,568,669,696
bytes (1,496MiB) of virtual KV capacity. Sparse backing grows1.375→2.75MiB without
moving its buffer addresses. Cancellation and injected pressure refusal propagate
through the scheduler without changing canonical cache state/backing; the next
request owner successfully writes and computes.

This qualifies **cache-only metadata plus scheduler APIs**, not a loaded model,
HTTP request owner, real rotation-producing graph, recurrent state, MTP inference
or complete `llama_context`. Material live-model savings and sustained correct
ejection-free inference remain unproven. Production routing/settings/controller,
weights, workloads and the replaced paused goal are unchanged. No model was loaded.

The strict **zero-observer measurement gate remains failed**: observer-private
memory increased4,096 bytes at the sparse-write endpoint. Its original analyzer
refusal is preserved. Native correctness is reported separately, not promoted by
waiving that memory gate. No full-pair isolated host-attribution pass is claimed.

## Saved geometry and independent capacity calculation

The read-only extractor verifies the saved native log SHA256:
`706cf6fd6754d3067e6ef6da8feed7961e24421f9e08f09d9921c7d29a9dde84`.
It requires consistent metadata and independently reproduces the Q8 announcements:

- Head width256,16 query heads,2 KV heads,131072 cells.
- Target10 KV-bearing layers:1,426,063,360 bytes (1,360MiB).
- Draft1 KV-bearing layer:142,606,336 bytes (136MiB).
- Per K/V row:256×2/32×34 =544 bytes; each layer has two caches.
- Original cache rotation metadata remains `n_rot_k=256`, `n_rot_v=64`.

The metadata objects compact the KV-bearing layers; they do not recreate the
original40-layer hybrid/recurrent model. Their weight-loading/inference methods
still throw. Rotation metadata and its native Hadamard initialization are kept,
but synthetic inputs are **stored-space** K/V. They neither exercise nor qualify
the real model's pre-cache rotation and post-attention inverse-rotation graphs.
Context capacity is unchanged; only16 initial cells plus one distant cell are
occupied. This is not a full-occupancy quality or performance test.

## Explicit capacity API and unchanged protections

The existing v1 buffer-type API retains its256MiB aggregate handle limit. A
separate v2 API requires `STRATA_VK_SPARSE_LARGE_FIXTURE=1`, an explicit capacity
argument and discovered sparse capabilities. Its aggregate ceiling is2GiB and
each sparse native buffer remains at most256MiB. GGML's existing context allocator
splits the target tensors into those buffers; no new allocator subsystem or
model-name routing is introduced. Actual sparse buffer count is8; dense count3
uses the native default allocation plan, with the same aggregate capacity.

Admission now explicitly covers **1,837,105,152 bytes**: the complete declared
KV capacity plus256MiB workspace allowance. Existing2GiB host-RAM/commit and1GiB
GPU cushions are additive. This does not reuse the earlier260MiB probe estimate.
Existing200,000,000-byte emergency floors, hardware/telemetry/ownership guards,
controller-work priority and180s bound remain unchanged. No pagefile, threads,
driver, precision, context, MTP, placement or workload adjustment occurs.

## Real scheduler input transfer and request lifetime

The fixture creates a real Vulkan backend plus CPU backend last, and calls:

```text
ggml_backend_sched_new / reset / alloc_graph
ggml_backend_sched_graph_compute_async
ggml_backend_tensor_get_async
ggml_backend_sched_synchronize
```

Cache-generated I64 indices and F32 K/V/query/F16 mask inputs are host-resident.
The scheduler performs the cross-backend input copies; the earlier fixture's
manual `ggml_backend_tensor_copy` workaround is absent. Normal cache copy and
attention outputs run on the same Vulkan backend, using actual cache layer views.
Independent packed-row comparison checks the resulting GPU state; host inputs
remain unchanged. Each adapter verifies598,400 packed bytes across the three
checks and all540,672 attention references. Complete output hash is
8068421301602415951 in both modes before/after distant growth and clear/restore.

The Vulkan registry now exposes the existing standard
`ggml_backend_set_abort_callback` interface that `llama_context` already discovers.
The implementation is fixture-gated and applies only to graphs containing owned
sparse buffers. A request-scoped userdata object is installed before submission,
kept alive through scheduler synchronization, then detached before retirement.
Graph contexts, host inputs and async readback destinations also outlive that
synchronization. Each subsequent graph resets scheduler allocations only after
the previous request is synchronized. This is **API-level asynchronous lifetime
qualification**, not proof of GPU preemption or overlapping request execution.

Observed ownership counters:

| Counter | Dense | Sparse |
| --- | ---: | ---: |
| Submitted / synchronized / retired requests | 5 /5 /5 | 7 /7 /7 |
| Standard abort-callback checks | 0 (no sparse graphs) | 12 |
| Scheduler splits | 5 | 7 |
| Read-only host-input scalar/index checks | 17,476 | 19,532 |
| Refused requests with preserved state/backing | 0 | 2 |

The sparse refusals test exact `GGML_STATUS_ABORTED` for pre-submit cancellation
and `GGML_STATUS_ALLOC_FAILED` for an injected128GiB **additional** growth reserve.
They do not exhaust host memory, relax a floor, cancel in-flight GPU work or prove
request-wide atomic growth under fluctuating external pressure. Native code checks
the full canonical state and backing/address hash before/after each refusal. The
following clean owner succeeds at the same distant cell, without stale userdata.
The actual HTTP/server owner and its response/retry handling remain untested.

## State, growth and memory observations

Target and draft use the actual cache class constructor/cpy/get/apply/state/clear
paths. Native canonical state is204,176 bytes in both modes, hash
8652459594676049439, including the original rotation metadata. Restore compacts
the distant cell as the native format specifies. Re-save is byte-identical; final
packed-row and attention checks pass. Whole-model recurrent/MTP context state and
malformed-state recovery are not covered.

| Observation | Dense | Sparse |
| --- | ---: | ---: |
| Logical KV capacity | 1,568,669,696 bytes | 1,568,669,696 bytes |
| Backing at create | 1,568,669,696 bytes | 0 |
| Backing after initial write | 1,568,669,696 bytes | 1,441,792 bytes |
| Backing after distant growth | 1,568,669,696 bytes | 2,883,584 bytes |
| Create system-commit delta | 1,625,051,136 bytes | 25,862,144 bytes |
| Create process-private delta | 1,610,649,600 bytes | 36,794,368 bytes |

These are **one normal-workload metadata pair's signed observations**, not exact
owned attribution or live-model savings. The create endpoints themselves have
zero observer deltas, but sparse write has +4,096 observer-private bytes and
−6,934,528 system-commit bytes despite positive native allocation: retain outside
movement rather than calling it negative allocation cost. No fully isolated pair
is admitted.28 censuses are complete; host commit limit remains54,607,749,120 bytes.
Do not add overlapping private/GPU/global counters, subtract the observer as a
universal correction, sum lifecycle deltas or replay the passing native pair just
to find quieter measurements.

Sparse backing avoids unused KV capacity, not occupied state or model weights.
Full occupancy ultimately needs full backing; this does not guarantee the model
fits under every workload. There is no material live-model memory result yet.

## Evidence and next gate

Private root: `D:\Codex\strata\model-setup\2026-11-11-scheduler-cache-v1`.

- `recipe-audit.json`, `recipe.txt`, `declaration.json`: pinned saved geometry and
  explicit full-footprint admission.
- `build-receipt.json`: current isolated candidate; first build succeeded.
- `scheduler-cache-{dense,sparse}-v1/result.json`: native pair, complete censuses
  and positive Job retirement. Both exit0, no guard abort.
- `strict-observer-analyzer-v1.py`, `strict-observer-analysis-refusal.json`:
  original failed zero-observer memory gate, preserved without modification.
- `scheduler-native-comparison.json`: native results explicitly separated from
  the **unqualified host-isolation gate**, with every nonzero observer delta.
- `before-*`: previous passing llama/Vulkan DLLs and touched source retained.
  Earlier manifests and every original failure remain immutable, not current
  candidate DLL pins. No production deployment or model routing occurs.

Next qualify actual rotation-producing cache graphs and the complete hybrid/
recurrent/MTP `llama_context` creation and request-owner/error-lifetime path.
Only after those integrations are safe should a separately declared guarded
live-model treatment measure material resource savings and sustained correct
inference. Preserve the replaced goal and completed project work. Ejection
prevention remains open; no decision, secret or manual action is needed now.

## Final verification

**329 CPU tests pass,one deliberate ownership skip (330 scheduled)**. Repository
checks pass159 Python syntax files /20 skills /22 PowerShell files. All214
protected hashes and25 deployed modules match; the original failed model report
and previous passing native DLLs/source are preserved. Both native Jobs retired
and their exact PIDs are absent. Final controller is idle/unloaded with no private
backend listener; replaced goal ID/objective/status/budget remain unchanged.

The closeout helper initially assumed the immediate v4 manifest pinned the Vulkan
types header; that lookup raised `KeyError` before closeout. The exception is
retained. The pre-patch header instead matches its explicit earlier protected
`build-padded-probe-v5-receipt.json` pin
`3626746ae75e197189a14a2d823cad7aa73febc86978c1ddd8fe67ef27be2282`.
Current header equals the declared callback-field patch applied to that preserved
source. No missing pin was silently accepted and no old manifest was rewritten.

CPU scratch is verified absent; two empty owned temporary directories were
removed. Reusable native builds/SDK and unique evidence stay in declared
locations. `final-verification.json` records these checks, the failed strict
observer gate and unqualified model/HTTP/live-inference gates. No commit, push,
publication, CI, production activation or new model load occurred.

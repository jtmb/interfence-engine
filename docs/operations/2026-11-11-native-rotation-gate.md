# Native rotation gate and request-boundary audit — 2026-11-11

> Follow-up: [actual Q8 arithmetic trace and residual-refinement candidate](2026-11-11-q8-reciprocal-attention-gate.md)
> now observe a one-ULP reciprocal discrepancy. The candidate matches initial
> packed cache bytes in a diagnostic but fails the unchanged attention gate;
> rotation/model/ejection acceptance remains open. Earlier unknowns below are
> historical and are superseded only by that explicitly scoped evidence.

## Outcome

**The real attention-builder rotation gate remains FAILED on exact packed Q8
bytes.** Two separate dense runs pass the attention-output checks up to the
first read-only check, then stop at layer0/key cell1. Both retire their owned
Jobs. No sparse rotation run, distant-growth/restore qualification, full model,
HTTP test or new paired memory comparison occurred.

The diagnostic narrows the divergence: **all180,224 captured GPU pre-quantization
K/V floats match the independent Hadamard transform exactly**. The first packed
row differs by one byte: GPU stores quantum64, CPU reference63. The exact native
division/reciprocal/rounding cause is not yet observed. No shader fix, tolerance
change, precision change or relaxed packed-state gate was used to call it a pass.

A separate **read-only native source audit refuses HTTP promotion**: decode maps
allocation failure to−2; the inspected server treats negative compute failures
as “Compute error,” releases processing slots, clears their prompt state and
throws. Abort code2 handling is explicitly marked TODO. This is not the safe
request-scoped wait/backpressure behavior required by the objective. It is source
evidence, not execution of deployed HTTP behavior or a new attribution of the
original model ejections.

Production's25-file recovery runtime, settings, weights, workloads and replaced
paused goal remain unchanged. Overall live-model savings and sustained correct
inference without RAM/commit ejections remain unproven.

## Real native graph, not a synthetic replacement for rotations

The fixture retains the saved target10/draft1 KV-bearing layers,256-wide heads,
16 query heads/2 KV heads, Q8_0 K/V,131072 cells,1,496MiB virtual capacity and
native256/64 rotation matrices. The existing weight-refusing metadata objects,
real CPU/Vulkan scheduler and request-lifetime controls are reused.

Writes now call **`llm_graph_context::build_attn`** with real
`llama_kv_cache_context` batch apply and native cache indices. That unmodified
builder invokes `llama_mul_mat_hadamard` on Q/K/V, writes the rotated cache,
builds attention and reverses V rotation on output. Read-only controls use the
unmodified `build_attn_mha` plus the same native Hadamard helper. Matrices come
from native cache input setters and match an independent parity-matrix oracle.
No graph/rotation/operator implementation was patched.

The actual native attention builder already sets **F32 accumulation**. This
existing policy is preserved; it is not a new override or a passing subset of
the earlier direct-flash-op fixture's default accumulation. Q8 types/context/
placement/MTP settings and the0.002 absolute tolerance remain unchanged.

The first write computes16 queries through the full builder; read-only controls
keep the earlier four logical queries and12–15 visible rows. Explicit synthetic
mask/data remain fixture inputs, not a whole model's input/mask construction.
The cache's real `get_n_kv` heuristic now supplies256 padded rows, not the old
fixed32-row window. The declared distant-cell phase would use65024 padded rows
and restore would return to256, but **neither later phase was reached**. Do not
claim the previous tiny sparse backing holds for those actual padded read spans.

The planned negative path applies actual batch metadata before submission and
uses native `seq_rm` to clean failed new positions, matching the native decode
cleanup pattern. Its rotated cancellation/pressure and next-owner tests are
declared but **unexecuted**, because dense failed first. Prior stored-space
scheduler refusal results remain valid only for their own earlier fixture.

## Original failure and diagnostic progression

1. **Version1, uninstrumented builder:** first build succeeded. Initial full-
   builder output passes720,896 references, maximum error0.00198115408. First
   read-only output passes180,224 references, maximum error0.00178511441. It then
   fails exact packed-Q8 comparison at layer0/key cell1. Exit1, no guard abort,
   Job retired. No sparse trial followed.
2. **Version2, retained pre-quantization outputs:** keeps every original gate
   and mathematical input. It retains SET_ROWS F32 input tensors for readback
   and captures the first actual/CPU packed mismatch. This can change allocation/
   fusion and is not presumed nonperturbing. It reproduces the same first failed
   coordinate and the same two numeric error maxima, then retires failed.
3. **Independent saved-byte audit:**22 tensors,16 rows×512 floats each,
   720,896 bytes total. Every GPU F32 K/V value equals the independent normalized
   parity-Hadamard transform. Native CPU packed bytes for the first bad row also
   reproduce independently. This localizes the **captured diagnostic** mismatch
   past its verified rotation inputs, not to an exact native quantizer instruction.

Each run has901,120 successful attention checks up to the failed packed gate.
Do not sum these repeated diagnostic checks into a completed lifecycle or promote
the numeric pass while ignoring packed-state failure. Each has four completed
endpoint censuses; eight total are **setup/write censuses**, not attribution of
the failed read-only computation.

First captured discrepancy:

| Quantity | Observed/reference value |
| --- | ---: |
| Key row /component | 1 /120 |
| F32 pre-quantization value | 1.482421875 |
| Block absolute maximum | 2.96484375 |
| CPU F32 scale | 0.023345226421952248 |
| CPU F32 reciprocal | 42.83530807495117 |
| CPU F32 normalized value | 63.499996185302734 |
| CPU stored quantum | 63 |
| GPU stored quantum | 64 |
| Packed byte offset in544-byte row | 128 |

There are **no exact halfway cases** in that row, and ties-to-even does not
reproduce the GPU bytes. The initial exact-tie hypothesis was refuted; its failed
CPU test, source and original audit are retained. Corrected tests require the
absence of such ties and separately test the oracle on genuine halfway inputs.
This correction does not waive either native packed failure. GPU internal
amax/scale/reciprocal/normalized values are unobserved; do not blindly patch
`round`, change precision or assert the first near-half discrepancy's exact cause.

## Request-owner source gate

The pinned, read-only source audit records:

- `src/llama-context.cpp:2026–2054`: failed/aborted ubatch positions are removed
  through `memory->seq_rm`; `GGML_STATUS_ABORTED` becomes2 and
  `GGML_STATUS_ALLOC_FAILED` becomes−2.
- `tools/server/server-context.cpp:4713–4735`: negative compute failures set
  “Compute error”; processing slots receive errors, release and call
  `prompt_clear`, then the path throws. Code2 abort handling is still TODO.

The prototype returns allocation failure for sparse admission pressure. Simply
routing it into this source path would **not implement state-preserving request
backpressure**. Before real-model activation, require a request-scoped admission/
retry/status contract, positive synchronization/lease retirement, preservation of
existing prefix/recurrent/MTP state, and a clean subsequent request. Do not treat
ordinary pressure as permission to clear all processing state, loop retries or
weaken emergency guards. Actual loaded-server behavior remains untested; the
original ejections retain their existing RAM/commit/guard evidence.

## Evidence and next action

Private root: `D:\Codex\strata\model-setup\2026-11-11-rotation-cache-v1`.

- Current isolated manifest: **`build-receipt-v2.json`**, diagnostic-only.
  Vulkan DLL is unchanged from the scheduler qualification; llama DLL adds only
  the fixture. Native graph/rotation source hashes are pinned before/after.
- Failed original: `rotation-cache-dense-v1/result.json`, `build-receipt.json`,
  `failed-dense-v1-{fixture.hpp,llama.dll}`. Preserve as failed.
- Failed readback: `rotation-cache-dense-readback-v2/result.json` and `capture/`.
  No corresponding sparse run exists.
- `rotation-capture-analysis-v2.json`: exact saved-byte proof and unresolved
  near-half quantizer arithmetic. Original audit and refuted hypothesis/test/
  source remain in separate immutable receipts.
- `request-boundary-source-gate.json`: source hashes, exact excerpts and explicit
  refusal of safe-backpressure/HTTP qualification, not a live server result.

Next instrument the actual quantizer arithmetic for the captured first bad block
without changing its inputs, then qualify a source-backed correction if needed.
Separately design and test the real request-owner pressure/abort path before any
full hybrid/recurrent/MTP `llama_context` treatment. No user decision, credential
or manual step is required. No unchanged GPU replay, sparse activation, model
load or production promotion is justified by this failed rotation gate.

## Final verification

**336 CPU tests pass,one deliberate ownership skip (337 scheduled)**; repository
checks pass164 Python syntax files /20 skills /22 PowerShell files. These do not
waive either native packed-Q8 failure. All214 protected hashes and25 deployed
modules match. Original runtime, prior passing scheduler DLL, failed version1
DLL/source, raw captures, refuted hypothesis and earlier failed observer-isolation
gate remain preserved. Vulkan and native graph/rotation implementations are
unchanged. Both new failed Jobs retired, exact PIDs absent; final controller is
idle/unloaded with no private backend listener. Replaced goal ID/objective/status/
budget and original model failure report are unchanged.

CPU scratch is verified absent and two empty owned temporary directories were
removed. Reusable native builds/SDK and unique failure evidence remain in their
declared locations for the next diagnostic. Append-only `final-verification.json`
records these checks and the still-failed rotation/request/model gates. No commit,
push, publication, CI, production activation or model load occurred.

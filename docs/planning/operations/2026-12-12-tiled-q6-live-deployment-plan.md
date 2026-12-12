# Plan: qualify the exact tiled Q6_K reader live

Subtask `mxkh87xe-13r-ppwzpc`. A plan, not a result. An independent review
of the first version requested changes; this version resolves them. No
installed runtime has been touched.

## What is actually established

- The tiled Q6_K MMVQ dot is byte-exact against the original layout on
  one quantized matrix at width one, two and eight, and at width eight it
  was also exact against eight serial width-one calls under the generic
  four-warp table (`2026-12-11_ornith-q6-w8.md`,
  `2026-12-11_ornith-q6-w8-generic.md`).
- A tiled MMQ loader matched dense MMQ bytes in 72 calls, slightly
  faster at width 20 and 0.009%/0.331% slower at width 64
  (`2026-12-11_ornith-q6-prefill.md`).
- In the combined projection/attention/GDN fixture the tiled reader was
  exact against the serial oracle but showed no timing gain versus
  aligned planes (`2026-12-11_ornith-q6-stack-tiled.md`).
- A selected-output mixed run was rejected: reverse medians rose 0.13%
  and 0.96% (`2026-12-11_ornith-q6-selected.md`).

So the exact change that passed every matched gate is the width-one and
width-eight synthetic projection screen, not the whole stack.

## Expected size, honestly bounded

At width one the tiled reader saved 0.1911 ms of a 7.3130 ms Q6_K pass.
Q6_K is about 7.7 ms of 21.7 ms projection time, and a token at 20 tok/s
takes about 50 ms, so the saving is under 1% of projection time and about
0.4% end to end. At width eight the batch saving was about 1.0 ms per
eight tokens, about 0.13 ms per token if every token were verified.
Realistic bound: at most 1%, and possibly no measurable change. The goal
is exact coexistence and measurement, not a large gain.

Telemetry shows the card fully occupied during a 28.7K-token prefill at
4% memory utilization, while an earlier decode sample read 44% memory
utilization. At 20 tok/s decode streams about 5.5 GB per token, roughly
110 GB/s or 38% of nominal bandwidth. So arithmetic is a plausible
lever, not the proven only lever, and this plan does not claim it is.

## Design

1. **Per-tensor selection, not one flag.** Each device tensor carries a
   layout attribute (original or tiled). The MMVQ launch reads it for its
   exact tensor. Converted and unconverted tensors coexist safely. A
   tensor is converted only when its block count is a multiple of 64 and
   its data pointer is tile aligned; a view with a non-aligned offset is
   left original. There is no mixed tensor: either all its blocks are
   converted or none are.
2. **All Q6_K consumers of a converted tensor must be tiled-aware.**
   MMVQ is (proven). MMQ's Q6_K loader is made tiled-aware too, since
   prefill above width eight uses it; the earlier 72-call screen showed
   exact bytes with a small width-64 cost. GET_ROWS (the embedding
   table) and any cuBLAS dequant path stay on original-layout tensors
   only. The output head, which MMQ and MMVQ both read, is converted
   only if both readers are tiled-aware in the same build.
3. **Upload hooks.** Conversion happens when the loader delivers weights,
   covering `ggml_backend_cuda_set_tensor_async`
   (`ggml-cuda.cu:2652`), the synchronous buffer `set_tensor`, the
   `_2d` variants, device-to-device `cpy_tensor` paths, and the pinned
   host buffer type registered at `ggml-cuda.cu:5650`. Only
   `GGML_BACKEND_BUFFER_USAGE_WEIGHTS` tensors are eligible, with
   per-tensor completion tracking, stream ordering, idempotence if a
   tensor is set twice, and no conversion before all chunks arrive. The
   original GGUF file is never modified.
4. **No per-request toggling.** Conversion is a one-time load-time step.
   CUDA graphs and concurrent slots therefore keep working, and there is
   no race around shared weights.
5. **Launch-table re-verification.** A native sm_75 build selects the
   Turing table (two warps at width eight), but the 13.8% width-eight
   result was measured while forcing the generic four-warp table. Before
   any live test, the standalone width-eight fixture must be rerun with
   the Turing table for both host and device, requiring byte equality
   with serial width-one output and recording whatever gain remains.
6. **Startup self-check.** After load, compare one MMVQ and one MMQ call
   from a converted tensor against the original layout in a scratch
   buffer, and refuse to serve on any mismatch. This guards the
   silent-wrong-output failure, which is worse than a crash.
7. **Build, package, activate.** Build the CUDA backend for sm_75 with
   PTX fallback, install it as a new backend version, activate through
   the controller's supported update path with rollback available.
   Owner approval is required before this step.
8. **Acceptance.** Matched AB/BA Pelican requests with seed 42 and the
   default sampler, at least eight samples per arm, byte-identical output
   required, and a pre-registered minimum effect of 1% on the median
   decode rate. Guard stops are attributed to the arm that caused them
   before any rollback decision; an unrelated stop, such as the known
   telemetry watchdog marker, is preserved and reported, not counted
   against the change. Rollback on any output difference or a measured
   regression.

## Risks

- Silent wrong output if a consumer misses the layout. Mitigated by the
  reader allowlist, the startup self-check and the byte-identical gate.
- Load-time conversion cost: the measured first conversion was
  227.96 ms for 105 MiB, so the model's Q6_K share adds seconds to load.
- Memory: one resident bank only, converted in place.
- Installed-runtime modification: new backend version with rollback,
  unchanged profile and guard.

## Status

Nothing is built or activated. Steps 1-6 are unstarted. Owner approval is
required before step 7.

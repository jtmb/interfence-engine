# Plan: qualify the exact tiled Q6_K reader live

Subtask `mxkh87xe-13r-ppwzpc`. This is a plan, not a result. It exists
so the only remaining path to a live gain has a reviewed sequence
before any installed runtime is touched.

## Why

The tiled Q6_K MMVQ reader is byte-exact against serial width-one calls
and the original layout in every synthetic test, including the
serial-exact four-warp width-eight configuration (13.805% and 13.814%
faster) and the combined projection/attention/GDN fixture (exact, no
timing gain versus aligned planes). None of it has ever run in the
installed server. Live decode is about 19-20 tok/s on long generations,
and telemetry shows the GPU fully occupied at 4% memory utilization,
so exact arithmetic savings are the only lever left inside the base
model's constraints.

## Pieces

1. **Native port.** Add the tiled Q6_K dot beside `vec_dot_q6_K_q8_1`
   in the vendored CUDA source, selected by a runtime flag, with the
   original path byte-identical when the flag is off. Reuse the
   verified mapping: ql at `local*128`, qh at `8192 + local*64`,
   scales at `12288 + local*16`, factor at `13312 + 2*local`, tile
   13,440 bytes per 64 blocks.
2. **Conversion at upload.** Convert Q6_K blocks in place when the
   loader copies them to the device (`ggml_backend_cuda_set_tensor_async`
   and the synchronous `set_tensor` path), only for whole owned tiles and
   only after all bytes arrive. No second resident bank. Preserve the
   original GGUF file bytes; the mapping is reversible.
3. **Consumer exclusions.** GET_ROWS (the embedding table) and any
   cuBLAS fallback or non-MMVQ Q6_K consumer must keep the original
   layout. Convert only tensors whose readers are all tiled-aware.
4. **Prefill.** Widths above eight use MMQ, which reads the original
   layout. Either keep those tensors unconverted or convert around the
   MMQ call; the earlier prefill screens found no gain for tiled MMQ, so
   the simplest exact choice is to convert only for MMVQ widths and
   restore before MMQ. This decision needs its own measurement.
5. **Build and package.** Build the CUDA backend for sm_75 with PTX
   fallback, install it as a new backend version, and record hashes.
   This is a deployment artifact and needs owner approval.
6. **Activation and acceptance.** Activate through the controller's
   supported backend-update path with rollback available. Then run the
   matched Pelican benchmark: same prompt, seed 42, default sampler,
   byte-identical output required, median of at least three resident
   samples compared with the current 18.94-20.13 tok/s baseline. Any
   regression, any output difference or any guard stop means rollback and
   no promotion.

## Expected size

The Q6_K projections are about 7.5 ms of roughly 21.6 ms of width-one
projection time, and the tiled reader saved 2.61% of that stack at width
one, so the end-to-end gain is expected to be a few percent at most. It
will not reach 60 tok/s. It is the only exact change that has passed
every matched gate so far.

## Risks

- Modifying the installed runtime. Mitigate with a new backend version,
  rollback, and the unchanged guard and profile.
- Conversion errors would corrupt weights. Mitigate with byte checks
  before and after every conversion in testing, and by keeping the
  original GGUF untouched.
- Idle-timeout and memory-pressure stops. Preserve markers as already
  documented.

## Status

Nothing is built or activated. Steps 1-3 are unstarted. Owner approval is
required before step 5.

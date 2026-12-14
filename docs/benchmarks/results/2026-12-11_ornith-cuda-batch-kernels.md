# Ornith GTX 1660 Ti: isolated CUDA batch-kernel screen

Card `mxjei8w2-8o-thetnc`, under `mxjbuvyu-61-amg4og`. This experiment
measured quantized matrix operators from the installed MMQ package.
It neither loaded Ornith nor started a private backend. Before and
after the run the controller was unloaded at the 131,072-token
configuration and no private backend was listening.

## Measurement

The installed `ggml-cuda.dll` SHA-256 was
`83f696e743bcffbfe1d770dab52fc18a65a59e2f88f546e80922f1ca6ac7cbcc`.
The probe used the library's ordinary graph API on two synthetic
resident weight matrices, with deterministic activations and a fixed
first input column across widths. Each entry is the median of 25
synchronized calls after separately measuring the first call for that
graph. The original script and raw results are in the owned artifacts
directory `nvidia-1660ti/2026-12-11_cuda-matmul-screen/`; the script hash
is `0e4350ba442371bc5f287f2f4a556c7c65726385d2f94945924346c5610628a8`.

| Activation columns | Q4_K, 4096 × 12288 (ms) | Q6_K, 4096 × 32768 (ms) |
| ---: | ---: | ---: |
| 1 | 0.1516 | 0.6051 |
| 2 | 0.1632 | 0.6500 |
| 4 | 0.2546 | 0.8749 |
| 8 | 0.4410 | 1.3694 |
| 9 | 0.4098 | 1.1480 |

Width 9 took 7.1% and 16.2% less time than width 8, respectively.
This is consistent with the dense dispatch boundary from MMVQ to
MMQ in `ggml-cuda.cu` and `mmvq.cu`; the probe did not instrument
individual kernel launches. First-use latency at width 9 was 24.08 ms
and 26.58 ms. Its first-column maximum absolute difference versus
width 1, divided by the maximum absolute reference output, was 0.866%
and 0.321%. Both passed the probe's 2% bound, but they were not
bit-identical. This is an arithmetic warning for full-model
greedy exactness, not evidence of a changed model output.

Using the best observed whole-model result, 26.435 tok/s with opt-in
GPU sampling (the matched default-sampler control was 20.276 tok/s),
the measured width-9/width-1 step ratios of 2.703× and 1.897× would
require 90.04% or 79.84% conditional acceptance at every draft
position to project 60 tok/s if applied to the whole step with zero
proposal or rollback time.
These are two illustrations under a constant-acceptance assumption,
not lower or upper bounds on whole-model throughput: the fractions of
time spent in those shapes, recurrent replay, KV access, target
sampling and availability of proposals remain unmeasured.

## Cold GPU sampler primitives

Using the same pinned DLL, two fresh processes used an isolated CUDA
cache directory: empty for the first process and reused for the
second. Each ran a small `add` control first, then an isolated
top-k/gather/sort/softmax/cumulative-sum graph over one deterministic
248,320-entry logit vector (top 40). In each process, the output after
the final timed call of each graph matched an independent CPU
reference. The first-call output was not checked separately. First
calls and medians over the next 20 synchronized calls are wall times.
No model server or model scheduler was in the probe.

| Graph | Empty cache first / warm (ms) | Reused cache first / warm (ms) |
| --- | ---: | ---: |
| Add control | 1,109.88 / 0.014 | 26.06 / 0.016 |
| Sampler primitives | 8,555.74 / 0.693 | 62.92 / 0.158 |

The isolated cache held seven files (14,080,699 bytes) afterward. The
8.556 s first sampler graph closely reproduces the observed 8.639 s
live first prefill in magnitude, without model loading or scheduler
reservation. This is evidence that CUDA first-use compilation/cache
state is material in the installed package; it does not apportion the
actual server's first prefill or account for the 171 MiB footprint
increase. The probe does not exercise RNG, tools, grammar, sampling
semantics, or the complete sampling graph. A candidate must account
for cold load plus first response instead of moving the wait to load.

## Decision

Prioritize a measured, same-width MMVQ versus MMQ comparison before
changing dense dispatch. The comparison must include cold and warm
costs and numerical checks; the current cross-width result cannot
select a threshold. The installed synthetic-acceptance option, if
exposed later through a reviewed guarded profile, could isolate
whole-target verification and rollback costs. Synthetic acceptance
cannot establish correctness, real proposal coverage or model speed.

For cold latency, prefer a sampler-only native-code build probe or
verified cache reuse over a full MMQ rebuild. Any live comparison
still needs fresh control/candidate processes, explicit cache state,
complete seeds and sampler settings, and unchanged cold total latency.

The historical Application, DxgKrnl and Resource Exhaustion event
query around the watchdog stop returned no relevant records. That
does not establish the cause of the missing sample. The existing
recovery policy leaves the stop fenced; neither the isolated GPU
operators nor the unloaded health check resolve it.

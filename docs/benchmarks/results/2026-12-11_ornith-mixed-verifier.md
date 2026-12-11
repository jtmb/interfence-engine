# GTX 1660 Ti: combined projection and recurrent replay screen

`mxjgqkyp-dt-rtaw7x` under `mxjbzotj-68-fzxoew`. A width-eight
batch with no rejection took 63.22–63.28 ms warm, versus 178.28–178.53
ms for eight serial passes. The 2.820× and 2.822× ratios apply only to
the synthetic work below. No token was generated or accepted.

## What ran

Read the GGUF directory to select all 249 Q4_K and Q6_K matrices other
than token embeddings. Use the listed shapes in directory order, moving
the output projection last. These represent 5,041,766,400 logical weight
bytes per pass, not measured memory traffic. The fixture repeats a
synthetic 256-row bank per type in two resident buffers, reuses their
prefixes and supplies synthetic F32 activations. This reduces residency,
can change caching and produces correlated rows. No original weights
enter the computation. In particular this is not a test of model placement.

One CUDA 12.4 compute_61 PTX executable uses the previously verified
four-warp, two-row width-eight MMVQ path and the vendored GDN launcher.
Each projection includes activation quantization. Each of the 24 QKV
projections feeds a packing kernel that scales its output into Q, K and V,
with fixed gate and beta. Each GDN starts at zero. Projections do not
consume preceding layer outputs. The serial control runs token-major,
passing each GDN state to the next token and keeping all eight reference
planes for comparison. It does not capture GDN inputs.

Batch execution copies 6.047 MiB of packed inputs into retained buffers
while running all eight positions. For a partial prefix it then replays
the selected length from the original state across all 24 instances,
writing 48 MiB of replacement states directly. Length eight uses the full
result. One stream synchronization ends each timed iteration. Allocation,
setup and validation transfers are outside timing. One process with CUDA
JIT caching disabled ran serial then lengths 1–8, then 8–1 and serial.
Only the first serial call sees first process use. Each entry shows first
call / median of nine following calls, in ms.

| Retained length | Forward | Reverse |
| --- | ---: | ---: |
| Serial, eight calls per projection | 517.7606 / 178.2842 | 177.6459 / 178.5345 |
| 1 | 62.4749 / 63.5550 | 61.7258 / 63.6838 |
| 2 | 61.1851 / 63.5987 | 62.5637 / 63.8252 |
| 3 | 62.0005 / 63.7546 | 61.4728 / 63.7439 |
| 4 | 61.4448 / 63.6328 | 62.1049 / 63.7831 |
| 5 | 62.1611 / 63.8121 | 62.0758 / 63.9373 |
| 6 | 61.6072 / 63.8590 | 61.3907 / 63.9597 |
| 7 | 62.6949 / 63.9059 | 62.5755 / 63.8918 |
| 8 | 61.4446 / 63.2224 | 60.8926 / 63.2763 |

After each position's final iteration the executable checked finite
outputs and byte equality against serial: 13,402,112 matrix floats,
786,432 full GDN scores and 12,582,912 final state floats. All 14
partial positions also matched the corresponding serial prefix scores
and state. The probe retained timing rows and output fingerprints,
not raw arrays. Across orders the fingerprints matched for each length.
This checks one synthetic input family, not greedy or sampled model output.

## Decision

For a step committing four tokens at 60 tok/s the budget is 66.667 ms.
Subtracting the length-four medians leaves 3.034 and 2.884 ms. One to
three tokens already miss their respective budgets on this fixture.
Five would leave 19.521 and 19.396 ms. These are illustrative per-step
budgets, not an acceptance distribution or an end-to-end bound. Missing
costs include drafting, attention and KV at long context, convolution,
normalization, layer dependencies, sampling and controller overhead.
Measure these before deciding whether a proposal method can pay for itself.
No change to production dispatch or the base model.

The first private attempt `2026-12-11_155522_mixed` failed compilation
before execution (mixed pointer types in one `auto` declaration). Separate
declarations fixed it. Run `2026-12-11_155544_mixed` completed all 18
positions. Controller unloaded at 131072 before and after, private port
closed at checks, preserved admission marker hash unchanged. In-app health
also confirmed the selected Ornith profile remained unloaded.

Private SHA-256 receipts:

- `results.json`: `b0e5c61e465d5316c9293081c823351af4c9df119129363a388fe51e3a782afe`
- `raw.txt`: `b2e371de7c02ecf15b604963b83a33bd608451fa27eb536d29f2f7c3e7876de0`
- `same_width_fixture.cu`: `8d53ed87184bb5b851d19b759ce8b4248c9a17d62a2c3bd27dab1ab44c891e57`
- `ops.inc`: `89a09a767fd2990449d33ebd336796e8aa88e4cbfb8b3fdff8c11e8965175192`
- `mmvq-dense.inc`: `fd438b9722968c81d4edfc673b1446f927af067c2c1a8fce64d8763a57e05e40`
- `gdn.inc`: `b11c46f0ad694b3eca6c3617a21f4be843ad6ecf59a7521da49addbd871678fc`

# Eight-query Q8 attention with serial arithmetic

GTX 1660 Ti, synthetic single-layer screen `mxjh2xyz-f1-3y9jl6`.
The final staged kernel took **7.1787 / 7.1896 ms** at 131,072 positions.
All 32,768 output floats matched the retained single-query control bit
for bit. This is a candidate for integration, not an inference result.

## Method

The fixture in `scripts/benchmarks/q8_attention_reuse.cu` targets only
the fixed causal case from `2026-12-11_ornith-q8-attention.md`: 16 query
heads, four KV heads, dimension 256 and eight queries at the end of the
cache. The Q8_0 cache is 272 MiB. The first variant instantiates the
vendored vector kernel for eight columns. The staged variant:

1. Quantizes queries with the serial Q8_1 routine. A warp scores 32
   keys, reusing each lane's packed key words across eight queries.
   Lanes exchange complementary query halves at offsets 16, 8 and 4,
   then finish each query at offsets 2 and 1. This keeps the serial
   reduction tree while distributing its intermediate results.
2. Stores masked F32 scores (64 MiB additional scratch). Four blocks
   divide the output dimensions, each updating eight accumulations per
   component from one dequantized value. Preserve the single-query
   occupancy search's three KV splits and four warps. Round the first
   weighted value of each 32-row group before fusing the rescale and
   addition, as observed in the serial PTX.
3. Combines splits with the vendored reduction. No weight or KV format
   change. No change to installed dispatch or the AMD path.

The Python helper `scripts/benchmarks/q8_attention_reuse.py` generates
the original inputs and checks the saved serial SHA-256 against every
first and final output. Build as a standalone shared library with CUDA
12.4 using `-shared -O3 -std=c++17 -use_fast_math -extended-lambda
-Xcompiler=/Zc:preprocessor --generate-code=arch=compute_61,code=compute_61`
and the vendored ggml `include`, `src` and `src/ggml-cuda` include roots.
The admitted worker passed the fresh library via `ctypes.CDLL` to
`measure`, with CUDA disk caching disabled. Compile timeout 90 s;
preflight required 4 GiB free physical RAM and the fixture required
2 GiB free GPU memory. Use an isolated process: CUDA errors are fatal.

## All attempts

Private run names start with `2026-12-11_`. `160449_reuse` failed
linking `ggml_abort` before execution; supplied a fatal assertion handler.
One preflight after `160658` refused low free RAM. The next build began
with 4,889,128 KiB free, above the unchanged threshold.

Each run has four positions A, B, B, A. Each cell is first call / median
of nine warm calls in ms. Host timing includes the attention and combine
launches through device synchronization. Allocation, occupancy lookup,
input copies and readback are outside timing. First calls are not
independent cold starts. S = eight separate single-query launches each
with a combine, F = fused eight-column vector, B = staged eight-column.

| Run | A | First A | First B | Second B | Second A |
| --- | --- | ---: | ---: | ---: | ---: |
| 160514 | S | 32.1834 / 31.4389 | 25.4847 / 25.5720 | 34.3109 / 25.6809 | 25.9806 / 27.6298 |
| 160658 | F | 29.7991 / 29.8845 | 8.7021 / 9.7816 | 10.5020 / 10.4209 | 26.6823 / 25.7970 |
| 160900 | F | 30.3333 / 27.9474 | 10.1590 / 11.5000 | 10.3479 / 11.5163 | 26.7564 / 25.6558 |
| 160951 | F | 30.1165 / 26.5155 | 6.7088 / 7.1787 | 8.7713 / 7.1896 | 27.5752 / 25.7510 |

Exception: B in 160514 was F, before staging. The first staged version
(160658) differed in 24,041 floats, max absolute error 2.794e-9. Reject
it. Explicit first-term rounding restored exactness in 160900. The final
160951 variant distributed the score reduction and fully unrolled the
remaining value loop. Its warm time fell 72.93% / 72.08% relative to
the paired fused control, clearing the 5% screen in both orders.

Earlier installed graph controls, not interleaved with these direct
launches: serial 27.5870 / 27.5987 ms, four pairs 23.6747 / 19.2137 ms,
two groups of four 18.4032 / 18.2784 ms, eight-wide 12.1751 / 11.3129 ms.
Final outputs matched serial and pairs; 32,767 floats differed from
the eight-wide tile result. Relative L2 error against CPU F64 remained
0.00482306, as for serial. Matching serial is not higher precision.

## Additional scale check

`161043_q8-scale` used seed 73281, standard normal F32 queries and
signed bytes drawn from -127 through 127, with independent per-block
scales uniform from 0.002 to 0.024 rounded to F16. Same causal mask.
The first and last arrays in every position matched the direct serial
result of the first library. This check did not use the uniform-scale
reference hash.

| Library A / B | First A | First B | Second B | Second A |
| --- | ---: | ---: | ---: | ---: |
| 160514 S / F | 33.1919 / 27.9586 | 28.1018 / 26.3042 | 26.4475 / 25.6193 | 24.3961 / 27.8066 |
| 160951 F / staged | 30.8067 / 26.3536 | 6.6161 / 7.7623 | 7.6464 / 7.0605 | 27.5848 / 26.0749 |

## Budget and limitations

Adding eight times the final uniform-scale warm medians to the separate
mixed verifier's 63.2224 / 63.2763 ms gives **120.6520 / 120.7931 ms**.
At eight committed tokens this leaves about 12.5 ms of 133.33 ms.
At seven, even 116.67 ms would be exceeded by those sums. This assumes
linear layer costs and omits actual placement, drafting, sampling,
convolution and integration. The extra scratch has not passed the live
memory gate. Two synthetic fixtures cannot prove production greedy
equivalence, long-context recall or sustained throughput.

Controller checks remained unloaded at 131072; marker hashes matched.
Private `results.json` SHA-256 receipts:

- `160514_reuse`: `123ef41920e8b3a7ce9c56ecb6faf0d63337357849b7a77b73730ba746d8795d`
- `160658_reuse`: `127f4c4895b99d1a77cc3ae4dc659da45856a5d8bce9a99563ba38fcc7bfee21`
- `160900_reuse`: `b8a85c6e07a0e0f514e26f630f6d3c892efd7eb3a141774e34410a4fa7ebc83b`
- `160951_reuse`: `67d42bbedcb9cfc248f22a1996e570e3ffae8b3690721ace47a7adf9c81d5695`
- `161043_q8-scale`: `f5bfeb6f5e7fe2488347d5b18939cd86c46bc1b7e6939cbe1720d6e7a7c21dec`

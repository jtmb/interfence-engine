# Ornith pelican decode on GTX 1660 Ti — 2026-12-11

**Decision:** keep the installed CUDA MMQ profile as the control. The sustained
drop reproduced in the native engine with and without streaming. The control
produced a complete, valid SVG; this does not qualify the 60 tok/s target.

## Matched transport control

One already-loaded Ornith 1.0 9B Q4_K_M (`b13146-cuda12.4-mmq`), 131,072
configured context, Q8 KV, through the shared controller. The exact prompt was
`Generate an SVG of a pelican riding a bicycle`. Seed 42, default sampler,
prompt caching off, no tool/system messages. The short position is a deliberate
128-token diagnostic, ineligible for acceptance. Full positions had an 8,192
token limit and stopped naturally. Their response IDs were distinct, and both
reasoning and visible SVG text matched byte-for-byte.

| Position | Prompt tokens / ms | Generated tokens / decode ms | Decode tok/s | Wall s | First reasoning / content s | Finish |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Short stream | 20 / 396.18 | 128 / 5,318.72 | 23.88 | 5.815 | 0.496 / — | length |
| Full stream | 20 / 218.36 | 2,354 / 116,264.03 | 20.24 | 116.553 | 0.289 / 6.521 | stop |
| Full non-stream | 20 / 211.64 | 2,354 / 115,930.78 | 20.30 | 116.210 | — | stop |

The client wall clock exceeded reported engine prefill plus decode by 71 ms
streamed and 68 ms unstreamed. This includes the proxy, client and any other
unreported intervals. The decode difference was 0.29%; transport cannot
explain a drop of tens of tokens per second. The in-app browser decoded the
untouched 400 × 300 SVG and rendered the bird and bicycle. The short control
measured 23.88 tok/s with the same request and model, versus 20.24 sustained;
the older 4K results are not a matched comparison.

## GPU evidence and remaining engine question

Samples every 500 ms during the full stream: 226 at P0, 6,000 MHz memory
clock, 1,995–2,025 MHz SM clock, median 98% GPU and 44% memory utilization.
Temperature went from 37 to 51 °C; power 92.8–110.7 W (100.8 W median).
The follow-on non-stream run reached 57 °C and 1,980 MHz median while decoding
slightly faster. These samples do not show a large clock collapse. Dedicated
usage was 5,757 MiB during both full runs. The guard's adapter-wide settled
shared reference was 3,769,479,168 bytes before and after; the source of that
shared allocation and its per-layer transfer cost are not established by
adapter totals. The guard stayed in monitoring, with no load or retirement
in this already-loaded comparison.

The GGUF tensor table contains 427 tensors, 8 full-attention layers and 24
recurrent layers, with no integrated MTP tensors. It contains 5,618,141,184
bytes of tensor extents; excluding the 572,129,280-byte embedding table
(only a selected row is read per token), the dense working set estimate is
5.046 GB/token. A 288 GB/s memory bus gives about 57.1 tok/s in the idealized
one-full-weight-read-per-token model, before attention and other overhead.
This estimate motivates target-verified multi-token decode; it is neither an
end-to-end measurement nor a limit for speculation.

Run identity: `2026-12-11_134213_pelican-installed-mmq`. The controller route
and shell benchmark use `scripts/benchmarks/pelican_decode.py`; raw output,
events and telemetry stay in the ignored artifact directory. This is a
short-prompt, sustained-decode diagnosis, not a filled-128K qualification,
fresh-load measurement, or production profile change.

## GPU-side sampling screen

The installed backend also accepts `backend_sampling: true` per request.
The candidate used the same prompt, seed, model, context, limits and cache
policy with the positions in reverse order. Both full candidates independently
stopped and produced byte-identical visible and reasoning text to the control.
The in-app browser decoded the candidate SVG at 400 × 300 as well.

| Candidate position, in run order | Prompt tokens / ms | Generated tokens / decode ms | Decode tok/s | Wall s | First reasoning / content s | Finish |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Full non-stream, first sampler use | 20 / 8,638.57 | 2,354 / 89,008.09 | 26.44 | 97.667 | — | stop |
| Full stream | 20 / 164.30 | 2,354 / 89,086.67 | 26.41 | 89.259 | 0.172 / 4.742 | stop |
| Short stream | 20 / 165.30 | 128 / 3,973.07 | 31.97 | 4.156 | 0.183 / — | length |

Full-position pooled decode improved **20.276 → 26.435 tok/s (+30.4%)**.
First native prefill with this sampler took 8.639 s, compared with 0.212–0.218 s
in the already-loaded full controls; subsequent candidate positions took about
0.165 s. GPU utilization read 0% from about 2.96 to 8.58 s of the first
position, including P8 at 4.49–8.58 s. First-use CUDA code generation is a
candidate explanation for that stall; the telemetry does not prove it. The full candidate stream
sampled at P0, 1,965 MHz median core / 6,000 MHz memory, 60 °C peak, 117.6 W
median and 5,928 MiB dedicated (171 MiB higher than the full control).
Run identity: `2026-12-11_134633_pelican-backend-sampling`. This screening result
did not reach 60 tok/s and does not support enabling the option by default.

After the sampling screen, Windows' process GPU-memory counters attributed
5,715,324,928 dedicated and 3,156,213,760 shared bytes to the exact resident
backend. This confirms substantial shared allocation in the model process.
It does not determine which buffers were fetched over PCIe during decode.

Retokenizing the control's reasoning and visible reply gave 2,351 tokens
versus 2,354 emitted. A causal most-recent n-gram lookback on that trace
with a 32-token maximum yielded 1.308 tokens per target step at a 12-token
match and 2.416 at a two-token match. At 26.435 tok/s this gives idealized
34.6 and 63.9 tok/s respectively, only if multi-token verification added zero
work and rollback cost nothing. This is a trace analysis rather than a live
speculation result; the two-token case leaves little overhead margin at the
current native rate and does not establish generalization beyond this reply.

## CUDA native code generation candidate

A CUDA 12.4 compiler-only probe used
`--generate-code=arch=compute_61,code=sm_75`. The disassembly reported native
`sm_75` and an instruction writing `0x262` (610), demonstrating that code
selection still sees Pascal features even though the binary is native to
Turing. This provides a way to test the first-use stall without switching
the GTX 1660 Ti to the stock Turing tensor-core kernel selection.

The candidate build added that flag to the existing 61-virtual/80-virtual
MMQ recipe. Ninja had completed 127 of 373 steps and started step 128 after
about 35 minutes. The build was stopped: it tested an explanation for
first-use latency and had no evidence of a material sustained-decode gain.
No candidate server was produced, loaded or promoted. The 60 tok/s target
remains unmet.

While compilation was running, the installed controller's telemetry watchdog
stopped the resident model and confirmed backend retirement. The report records
`Required telemetry watchdog timeout at unknown`. This establishes the stop
and its timing, but does not identify the reason telemetry stopped arriving.
The controller remained reachable; the guard record was preserved and the
model was not reloaded.

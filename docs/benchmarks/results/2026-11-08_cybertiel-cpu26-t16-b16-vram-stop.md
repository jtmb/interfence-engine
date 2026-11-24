# CyberTiel CPU26/t16-b16/none-load matched screen: dedicated-VRAM guard stop

Date: 2026-11-08, America/Toronto.

**Outcome: the first control loaded and began the request, then stopped at the
unchanged dedicated-GPU reserve.** It retired cleanly. ReBAR positions2–3 and the
final control were not attempted; there is no complete answer or matched
performance/correctness result. Do not replay this exact CPU26/t16/b16 control.

## Plan and observed stop

The fresh ABBA changed only the prompt-evaluation pool from the prior t16/b12
schedule to16 batch threads, keeping16 decode threads. Both matched arms were to
use CPU26 gate/up placement and `--load-mode none`; only the candidate enabled the
exact-GPU capability-verified ReBAR policy. The pinned UD-Q4_K_XL artifact,
integrated MTP, context131072, Q8 target/draft caches, ubatch128, batch512, exact
V2 request/sampler, image floor, output bound and all resource guards were fixed.

The control became ready in18.407 seconds and processed the8,192-token prompt at
313.11 tokens/s. Native decode reached302 tokens at49.39 tokens/s before the
guard stopped it; no complete answer or oracle verdict exists. Peak dedicated use
was20,400,103,424 of21,458,059,264 bytes, leaving1,057,955,840 bytes (about0.985GiB),
15.06MiB short of the required1GiB reserve. That is the recorded primary stop.
Shared-GPU growth was107.27MiB at the abort sample, below its128MiB sustained
threshold; minimum available RAM was7.31GiB and commit headroom13.72GiB, above
their floors.

Native logs showed CPU model buffer8,067.31MiB and Vulkan model buffer13,618.16MiB;
no new native error or telemetry failure was recorded. The owned backend and both
workers retired; installed profile/catalog hashes remained unchanged. No ReBAR
candidate arm ran.

## Next distinct experiment

The next predeclared candidate keeps16 decode and16 batch threads, but moves gate/up
expert tensors in layer26 to CPU as well (CPU27 placement). This targets the
measured dedicated-reserve shortfall with a separate placement; prior CPU-layer
moves reduced the Vulkan model buffer by288MiB, but CPU27 allocation/headroom and
performance remain unmeasured. Both control and candidate use the same CPU27
placement and none-load mode; only candidate-scoped ReBAR differs. No guard or
correctness threshold is lowered, and no model capability/quantization/cache is
changed.

Private raw evidence:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_045844_506467_cybertiel-cpu26-t16-b16-min1024-none-rebar-abba-host-screen\`

# CyberTiel CPU26/t12/none-load matched screen: bounded timeout

Date: 2026-11-08, America/Toronto.

**Outcome: the first control loaded but the exact V2 coding request again
exceeded the unchanged 180-second action bound.** It retired cleanly before
correctness qualification; candidate/ReBAR positions 2–3 and final control were
not attempted. No matched rate, correctness verdict or ReBAR result exists. Do not
replay this exact CPU26/t12/none-load control.

## Configuration and retained observations

This was the separately predeclared follow-up to the CPU26/mmap timeout. It kept
gate/up expert tensors in layers 0–25 on CPU, down projections on GPU,
UD-Q4_K_XL, integrated MTP, context 131072, Q8 target/draft caches, ubatch 128,
batch 512, exact V2 request, and all resource guards. This first control used
`--load-mode none`, `--threads 12`, `--threads-batch 12`, and retained the
host-visible Vulkan-memory disable. The ReBAR candidate was not started.

The model became ready in 17.531 seconds. Native logs show 8,192 prompt tokens
processed in 24.73 seconds (331.25 tokens/s); decode reached 7,808 generated tokens
at 51.47 tokens/s before bounded retirement. These progress lines are diagnostics,
not a completed response or TPS/correctness measurement. The callback ended before
the answer's natural stop and frozen oracle checks.

No resource guard fired: minimum available RAM was 8,655,687,680 bytes (about 8.06
GiB), minimum commit headroom 16,141,004,800 bytes (about 15.03 GiB), and peak
dedicated-GPU use 20,083,281,920 of 21,458,059,264 bytes, leaving about 1.28 GiB
above the required 1 GiB reserve. The loaded Vulkan model buffer was 13,618.16 MiB;
`none` mode reported an 8,067.31 MiB CPU model buffer. Model, action worker and
telemetry worker retired cleanly; the installed profile/catalog remained unchanged.

## Next distinct test

The decode rate stayed near the prior CPU26/8-thread partial diagnostic, while
prompt processing was faster than the prior 8-thread run. The next predeclared
screen will keep batch evaluation at 12 threads and test 24 decode threads (the
Ryzen 5900X exposes 12 physical/24 logical processors). Control and candidate will
both use CPU26, `--load-mode none`, `--threads 24`, and `--threads-batch 12`; only
the candidate will enable the already capability-verified ReBAR policy. This
isolates ReBAR while trying a distinct decode scheduling setting. It retains the
exact task, sampler, output bound, resources, correctness gates and retirement
rules; its completion and performance remain untested.

Private raw evidence:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_041325_876389_cybertiel-cpu26-t12-min1024-none-rebar-abba-host-screen\`

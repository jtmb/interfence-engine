# CPU24/min1024 Doom-path attempt stopped by the shared-GPU guard

Date: 2026-11-08, approximately 01:59–02:10 America/Toronto.

**No Doom gameplay or inference-speed result was established.** The qualified
CPU24/min1024 plan loaded through the native guarded controller. Its first local
CyberTiel Low generation request was stopped by the unchanged sustained shared-GPU
growth guard. No retry or guard change followed.

## Exact treatment and stop

The process-scoped controller option
`--cybertiel-benchmark-cpu24-v2-vision-min1024` was added and CPU-tested. The
no-load check verified the qualified CPU24 gate/up placement, `--no-op-offload`,
`--image-min-tokens 1024`, pinned vision projector, Q8 caches, 128K context, and
the original 8 GiB startup/5 GiB live/4 GiB hard RAM+commit, 1 GiB dedicated-GPU,
shared-growth, paging, native-error, telemetry, ownership and retirement guards.
The option is isolated from ordinary launches and cannot combine with the older
placement switches. **19 guarded-backend tests and 4 routing tests passed.**

One controller load succeeded; the candidate was reported `ready`. One generation
request then returned the exact guarded error `sustained shared GPU growth`. The
guard report records a 128,720,896-byte shared-GPU baseline and a 272,482,304-byte
peak (143,761,408 bytes / about 137 MiB growth), beyond the existing sustained
threshold. This is host telemetry; no separate process attribution is claimed.
Minimum available RAM was 11,737,661,440 bytes (about 10.93 GiB), and minimum
commit headroom was 27,726,770,176 bytes (about 25.82 GiB). The guard stopped and
retired native model PID 12904, its action worker and telemetry worker; its
admission witness was retained as `admission-retired.json`.

The OpenCode Low request ended with `Inference controller: model stopped: sustained
shared GPU growth`. Its captured JSONL contains no virtual-controller tool-call
event. Afterward Toshiba still showed the Flycast `Crazy Taxi (USA)` load-failed
screen; the virtual pad was disconnected and its stream inactive. Therefore Doom
was not launched or played, and no completion, control performance, or speedup is
claimed.

The owner-scoped controller was retired through its authenticated API and its
process exited. Model/controller PIDs and ports 8082/19082/19083 were confirmed
clear. No unrelated workload was stopped, no RAM was freed, and no TV configuration
was changed.

Private run root:
`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_015623_021_cpu24-min1024-doom-toolpath`.
Guard result:
`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\2026-11-08_015926_649229_benchmark-cybertiel-UD-Q4_K_XL\result.json`.

The previously completed min1024 code/vision screen remains a correctness and
vision qualification only; its single-run token rates are not a matched speedup.
The overall inference-improvement and Doom objectives remain open. Do not replay
this stopped request or relax/free resources to force a rerun.

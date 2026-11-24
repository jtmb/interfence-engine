# CyberTiel CPU26/t16-b12/none-load matched screen: shared-GPU guard stop

Date: 2026-11-08, America/Toronto.

**Outcome: three answers completed correctly and retired cleanly; the fourth
scheduled control stopped on the unchanged sustained shared-GPU-growth guard.**
The ABBA is incomplete, so there is no two-pair aggregate and no acceptance or
promotion. Preserve all four positions; do not replay the failed t16/b12 control
unchanged.

## Predeclared comparison and completed answers

The fresh ABBA compared CPU26/t16-decode/t12-batch with `--load-mode none` in both
arms; only the candidate enabled capability-verified host-visible Vulkan memory.
UD-Q4_K_XL, integrated MTP, context 131072, Q8 target/draft caches, ubatch 128,
batch 512, the exact V2 coding request and sampler, resource guards, 180-second
action bound and cleanup policy were unchanged.

Positions 1–3 each produced the complete 8,015-token answer, natural stop, passing
600-case interval oracle, ordered retrieval, fresh request identity and clean
backend/action/telemetry retirement:

| Position | Arm | Decode tok/s | Prefill tok/s | Wall s | Result |
| ---: | --- | ---: | ---: | ---: | --- |
| 1 | Control | 52.078 | 336.935 | 179.265 | Correct, complete |
| 2 | ReBAR | 59.844 | 351.553 | 158.234 | Correct, complete |
| 3 | ReBAR | 53.249 | 309.297 | 178.141 | Correct, complete |
| 4 | Control | — | — | — | Stopped by shared-GPU-growth guard |

The first pair therefore shows ReBAR +14.9% decode and +4.3% prefill. The second
ReBAR answer is valid by itself but has no completed matched control; it cannot
close the predeclared pooled and paired-geometric gate.

## Position-4 guard witness

The final control loaded and began the same request. The native log reached the
8,192-token prompt at 331.81 tokens/s and 4,318 generated tokens at 50.90 tokens/s
before retirement. Shared-GPU use rose from 158.258 MiB to 288.059 MiB, a 129.801 MiB
increase; the existing policy stops when growth remains above 128 MiB for 0.5 s. The
guard's primary stop was `sustained shared GPU growth`, not inference timeout or
provider failure. At the stop, minimum available RAM was 6.72 GiB, minimum commit
headroom 13.67 GiB and peak dedicated use left 1.20 GiB of the adapter budget, above
the required 1 GiB reserve.

The owned backend and both workers retired; installed profile/catalog hashes
remained unchanged. Partial native progress is diagnostic, not a complete answer,
correctness verdict or TPS/prefill measurement. Candidate-only ReBAR memory policy
was not active in this stopped control; no fourth-position comparison exists.

## Next distinct experiment

The next t16/b16 schedule stopped on dedicated-GPU headroom before a complete
answer; see the [t16/b16 VRAM stop](2026-11-08_cybertiel-cpu26-t16-b16-vram-stop.md).
Its unchanged1GiB reserve was short by15.06MiB, so do not replay that CPU26 control.
The next distinct plan moves layer26 gate/up experts to CPU (CPU27), retaining
t16/b16, none-load in both arms and candidate-only ReBAR; all other guards remain
unchanged. Its allocation, correctness and performance are not yet known.

Private raw evidence:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_043451_068917_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen\`

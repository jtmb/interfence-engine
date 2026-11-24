# CyberTiel CPU26/t24-b12/none-load matched screen: shared-GPU guard stop

Date: 2026-11-08, America/Toronto.

**Outcome: the first control was stopped by the unchanged sustained shared-GPU
growth guard.** The model loaded and the V2 request began, but no answer completed
and no oracle verdict or matched speed result exists. Candidate/ReBAR positions
2–3 and final control were not attempted. Do not replay this exact t24/b12 control.

## Plan and observations

This predeclared CPU26 variant used24 decode threads and12 batch threads, with
`--load-mode none` and host-visible Vulkan memory disabled in the control. It kept
CPU gate/up placement through layer25, UD-Q4_K_XL, integrated MTP, context131072,
Q8 target/draft caches, ubatch128, the V2 request, sampler, image floor, projector,
180-second action bound, and all other resource/correctness/retirement guards.
The ReBAR candidate was never started.

The model became ready in18.875 seconds. It processed the8192-token prompt at
about299.22 tokens/s. Decode reached3,579 tokens at53.57 tokens/s before the
guard stopped the owned process. Shared-GPU use rose from158.809MiB to286.859MiB,
a128.051MiB increase crossing the existing sustained-growth threshold. The
recorded peak dedicated use left about1.23GiB of the adapter's21,458,059,264-byte
budget; minimum available RAM was about7.45GiB and commit headroom about14.38GiB.
The reported primary stop was shared-GPU growth, not the dedicated-GPU reserve,
RAM/commit floor, inference timeout, or provider failure.

The backend, action worker and telemetry worker retired cleanly; installed
profile/catalog hashes remained unchanged. The partial prompt/decode progress is
diagnostic only. There is no complete answer, correctness verdict, ReBAR effect,
or TPS/prefill comparison.

## Next distinct candidate

The subsequent CPU26/t16-b12 schedule produced three complete correct answers,
then its final control hit the unchanged shared-growth guard; see the
[t16/b12 report](2026-11-08_cybertiel-cpu26-t16-b12-shared-stop.md). The t16/b16
follow-up then stopped at the dedicated-VRAM reserve; see the
[t16/b16 report](2026-11-08_cybertiel-cpu26-t16-b16-vram-stop.md). Neither ABBA is
complete or accepted. The next distinct plan moves layer26 gate/up experts to CPU
with t16/b16, none-load in both arms and candidate-only ReBAR; its result is not
yet known.

Private raw evidence:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_042611_620103_cybertiel-cpu26-t24-b12-min1024-none-rebar-abba-host-screen\`

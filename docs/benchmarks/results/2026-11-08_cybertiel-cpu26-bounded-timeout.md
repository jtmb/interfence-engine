# CyberTiel CPU26 matched screen: bounded inference timeout

Date: 2026-11-08, America/Toronto.

**Outcome: the model loaded, but the frozen code request did not complete within
the existing 180-second action bound.** Position 1 was retired cleanly; positions
2–4 were not attempted. No correctness verdict or matched speed result exists.
The timeout is retained; the same CPU26/mmap/V2 request is not replayed unchanged.

## Configuration and guard outcome

The fresh CPU26 control moved only layer25 gate/up expert tensors from GPU to CPU
relative to CPU25; down projections stayed on GPU. It retained UD-Q4_K_XL,
integrated MTP, context131072, Q8 target/draft caches, ubatch128, batch512,
eight threads, the matched projector, image floor1024, and the exact domain-v2 code
request. All RAM/commit, dedicated-GPU, shared-GPU, paging, native-error, telemetry,
ownership, correctness, and retirement guards remained enabled.

The mmap load initialized in17.344 seconds with a13,618.16MiB Vulkan model buffer.
Peak dedicated use was20,015,386,624 of21,458,059,264 bytes, leaving1,442,672,640
bytes (about1.34GiB), above the unchanged1GiB reserve. Minimum available RAM was
8,992,886,784 bytes and commit headroom24,835,715,072 bytes. The guard did not
report a resource stop; the bounded inference action itself timed out. Model,
action worker and telemetry worker retirement all verified true, and installed
profile/catalog hashes remained unchanged.

Native logs show prompt processing reached8,192 tokens at about289 tokens/s and
decode had reached7,583 generated tokens at roughly51 tokens/s when the bound
expired. Those are partial diagnostic observations only—not a complete answer,
final pooled rates, correctness, or acceptance evidence. No prefill/decode TPS
comparison is claimed.

## Evidence and next distinct experiment

Private evidence is under:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_035627_413616_cybertiel-cpu26-min1024-rebar-none-abba-host-screen\`

The subsequent CPU26/t12/none-load control timed out at7,808 generated tokens;
the t24-decode/12-batch control later hit the unchanged shared-GPU growth guard.
See the [t12 timeout](2026-11-08_cybertiel-cpu26-t12-none-load-timeout.md) and
[t24/b12 guard stop](2026-11-08_cybertiel-cpu26-t24-b12-shared-stop.md) reports.
The subsequent CPU26/t16/b12/none-load ABBA produced three complete, correct
answers, but its final control hit the unchanged sustained shared-GPU-growth guard;
see [the incomplete t16/b12 report](2026-11-08_cybertiel-cpu26-t16-b12-shared-stop.md).
Its first pair favored ReBAR, but the missing fourth measurement prevents any
two-pair aggregate or acceptance. The distinct t16/b16 follow-up stopped just
below the dedicated-GPU reserve before correctness qualification; see
[the t16/b16 VRAM stop](2026-11-08_cybertiel-cpu26-t16-b16-vram-stop.md). The next
distinct comparison moves layer26 gate/up experts to CPU (CPU27) while retaining
16 decode/16 batch threads, none-load in both arms and candidate-only ReBAR.

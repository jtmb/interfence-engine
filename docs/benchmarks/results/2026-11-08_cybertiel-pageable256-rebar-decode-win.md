# CyberTiel decode win: pageable256 + ReBAR

Date: 2026-11-08, America/Toronto.

**TPS phase passed:48.230→56.000tokens/s pooled (+16.11%); paired-geometric gain
+16.11%.** All four scheduled answers completed naturally, passed the unchanged
600-case coding oracle and ordered retrieval, matched the frozen request, and
retired backend/action/telemetry workers cleanly. The owner explicitly accepted
the decode improvement and changed optimization order to **1.TPS,2.prefill**.
Prefill is not mislabeled as improved: pooled410.76→400.44tokens/s (−2.51%).

## Exact matched treatment

Both arms: same pinned CyberTiel UD-Q4_K_XL/integrated MTP3, context131072, Q8
target/draft caches, BF16 projector/image floor1024, allocated CPU gate/up layers
0–25 (all down projections on GPU),16 decode/12 batch threads, batch512/ubatch256,
and pageable CPU intermediates. The private loader DLL is the previously tested
pageable build; all original CPU/Vulkan/other DLL hashes are unchanged. Only the
candidate enables capability-verified coherent host-visible device-local Vulkan
memory (ReBAR); the control retains its process-local disable.

Original5GiB physical and commit stops,8GiB startup RAM/commit,1GiB GPU reserve,
shared-growth/paging/error/telemetry/ownership checks and180s inference bound were
active. This run did **not** use the separately authorized lower RAM floors.
Installed profile/catalog hashes remained unchanged; no replacement was installed.

## Every position

Each request had8538 actual prompt tokens,7535 generated tokens including reasoning,
zero reused prompt tokens, fresh native request identity and natural `stop`.

| Position | Arm | Load s | TTFT s | Decode tok/s | Prefill tok/s | Request wall s |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Control | 16.484 | 21.282 | 47.822 | 402.120 | 178.813 |
| 2 | ReBAR | 18.641 | 22.110 | 55.959 | 386.442 | 156.750 |
| 3 | ReBAR | 18.375 | 20.594 | 56.027 | 415.497 | 155.062 |
| 4 | Control | 17.562 | 20.375 | 48.631 | 419.779 | 175.297 |

Pair1 decode+17.01%; pair2+15.21%. Pooled calculation uses all15,070 output tokens
per arm divided by raw decode seconds:312.461373control and269.105276ReBAR.
Mean request wall time177.055→155.906s (−11.95%). Candidate load time did not
improve. Every position had8031 native draft tokens and4857 accepted, confirming
actual MTP work; retained raw decode is reasoning-inclusive, **not correct-code
TPS**. Final code correctness is reported separately.

## Resource and quality limits

Across all four processes, minimum available RAM5,767,557,120bytes, minimum commit
headroom11,551,776,768bytes, peak dedicated GPU20,365,922,304bytes of21,458,059,264,
and peak shared257,064,960bytes. Every native log confirmed `CPU` compute buffers
(76.53MiB target;8.77MiB draft) instead of pinned `Vulkan_Host` compute buffers.
No resource/error/telemetry stop fired. Dedicated reserve margin is small; do not
increase GPU allocations blindly.

This closes the two-pair **decode screening** gate, not prefill, occupied-near128K,
native-provider/Doom, broad quality, or installed-profile promotion. The original
immutable summary retains `joint_speed_screen_met:false` under its original joint
decision rule; the owner's subsequent TPS-first acceptance is recorded here rather
than rewriting that evidence. No oracle, model quantization, expert count, context
capacity, sampler, output allowance or cache precision was relaxed.

## Next TPS experiment

Compare this qualified CPU26/MTP3/ReBAR/pageable256 control against CPU27/MTP6 with
the same ReBAR/pageable256 settings. Layer26 gate/up accounts for301,989,888bytes
of model storage moved GPU→CPU to offset deeper recurrent state. No prefill tuning.
Screen the first fresh pair; if decode gain is below5%, retain both results and
do not spend positions3–4. A promising pair continues to the full ABBA; final
correctness, guards and retirement still apply. Prefill remains reported, deferred.

Private immutable evidence:
`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_062302_057250_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256\`.
No-spawn declaration: same date, `2026-11-08_062248_cpu26-t16-b12-none-pageable-u256-rebar-predeclaration`.
Private loader receipt SHA256:
`f5cce4b06aff7bdefb8c74cba6e3949639d5ed99b58ffac197368817467e876d`.

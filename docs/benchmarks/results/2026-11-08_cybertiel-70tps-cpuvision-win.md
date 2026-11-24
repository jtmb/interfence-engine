# CyberTiel70TPS target passed:74.03TPS with correct code and real vision

Date:2026-11-08, America/Toronto. **Complete fresh B/A/A/B passed:** reasoning-
inclusive decode59.971→74.030TPS (**+23.44%**) and prefill546.030→775.202tokens/s
(**+41.97%**). Both candidate answers exceeded73TPS. All four coding answers
passed the unchanged600-case oracle, ordered retrieval and natural completion;
all four subsequent real-image assertions passed with1,075 actual image tokens.
Every resource guard held and every backend/action/telemetry worker retired.

This meets the70TPS **host-screen** target. It is not installed-profile promotion,
near128K occupied-context qualification, native-provider or broad quality acceptance.
The working installed profile/catalog were preserved byte-for-byte.

## Owner-approved treatment and exact invariants

Control:the qualified CPU26/t16-b12/MTP3/ReBAR/pageable512 winner, with the BF16
vision encoder on Vulkan0. Candidate:

1. Gate/up expert layers0–15 remain CPU; layers16–25 move CPU→GPU. All down
   projections and the integrated MTP head remain GPU. Native model buffers
   changed CPU8067.31→5187.31MiB and Vulkan13618.16→16498.16MiB, matching exactly
   **2880MiB** of unchanged gate/up tensors moved to GPU.
2. The **same BF16 vision encoder** moves to CPU (`--no-mmproj-offload`). The
   owner explicitly selected **Test CPU vision** after the image-latency tradeoff
   was explained. Vision was neither removed nor requantized.
3. Maximum MTP draft length3→2 frees recurrent verification workspace. Actual
   native `n_rs_seq=2`, draft-token generation and acceptance confirm real MTP;
   no head weights, expert or capability was removed.

Everything else stays fixed:exact CyberTiel UD-Q4_K_XL GGUF and BF16 projector,
all experts,131072 context capacity, Q8 target/draft caches, batch512/ubatch512,
16 decode/12 batch workers, same runtime files, ReBAR, pageable CPU workspace,
frozen V2 request/sampler/thinking/output cap8192 and unchanged independent tests.
No new model or runtime build was needed. No drivers, clocks, pagefile, processes,
global cache policy or TV state were changed by the agent.

Default8GiB startup RAM/commit,5GiB live RAM/commit,1GiB GPU reserve and existing
shared-growth/paging/error/telemetry/ownership checks remain. The180s callback
bound covers **coding plus the following image request**, not180s per phase.

## Every scheduled position

Each coding request had8538 actual prompt tokens, zero cached/reused tokens, a
unique native request ID and matching client/engine counts. Each vision request
also had its own distinct ID and completed naturally.

| Position | Arm | Load s | Code TTFT s | Prefill tok/s | Decode tok/s | Code output tokens | Code wall s | Image wall s |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | CPU16/MTP2/CPU-vision |13.312 |11.000 |778.111 |74.261 |5215 |81.204 |23.969 |
| 2 | CPU26/MTP3/GPU-vision control |13.844 |15.657 |545.997 |59.992 |4523 |91.032 |24.203 |
| 3 | CPU26/MTP3/GPU-vision control |15.704 |15.656 |546.063 |59.924 |4523 |91.110 |23.343 |
| 4 | CPU16/MTP2/CPU-vision |13.328 |11.078 |772.316 |73.773 |5215 |81.750 |23.953 |

Fresh paired decode gains:+23.78%/+23.11%; prefill:+42.51%/+41.43%. Independent
pooling from all raw counts/milliseconds—not the fastest position—confirmed:

| Metric | Control | Candidate |
| --- | ---: | ---: |
| Pooled reasoning-inclusive decode TPS |59.971451 |74.030158 |
| Pooled native prefill tok/s |546.030104 |775.202350 |
| Mean coding request wall s |91.071 |81.477 |
| Mean image-request TTFT s |19.8745 |22.1640 |
| Mean complete image-request wall s |23.773 |23.961 |

Candidate coding replies are **longer**,5215 versus4523 tokens, and still finish
sooner; do not present wall-time change as TPS or omit reasoning from the rate
description. Code draft/accepted counts were4240/3095 per candidate reply versus
4632/2978 per control. Different generated text/acceptance limits universal speed
claims; independent correctness was required for every position.

The predeclared gate required>=5% pooled/paired-geometric decode and no pooled/
paired-geometric prefill regression, in addition to all quality/resource/retirement
gates. `u512_speed_screen_met:true` and `target_70tps_met:true`. The runner cannot
accept this CPU-vision trial from text alone: real-image correctness, native image
allocation and expected CPU/Vulkan encoder evidence are required in every arm.

## Vision tradeoff and tight GPU margin

The original frozen menu/HUD image/reference was retained. All four visual
assertions passed, native image batches were512+512+51=1075 tokens, and the complete
encode/sampler/native-token match was verified. Candidate logs confirm `CLIP using
CPU backend`; controls confirm `CLIP using Vulkan0 backend`.

Image TTFT increased about **2.29s** on average. Complete visual request wall time
was nearly unchanged in this narrow test, but that is **not** proof that CPU image
encoding is equally fast: timestamp intervals around the encoder were8.43–8.47s
on CPU versus0.54–1.33s on GPU. These are wall-log intervals, not isolated GPU
kernel timers. Faster language processing and differing visual output lengths
(131candidate versus269control tokens) mask much of the encoder cost. Visual
prompt counts also differ10181/10250 because the same image recipe includes the
preceding generated code. Report the tradeoff rather than claiming no regression.

Across all four positions:

- Minimum available RAM16,352,329,728bytes; commit headroom23,224,037,376bytes.
- Peak dedicated GPU20,364,730,368bytes; shared91,213,824bytes.
- Only **18.68MiB beyond the mandatory1GiB GPU reserve** at sampled peak during
  vision. This is an aggressive, low-margin configuration, not a recommendation
  to weaken the reserve or assume it fits beside additional GPU workloads.
- No telemetry/resource/error stop; exact backend/action/telemetry retirement
  passed, and live installed profile/catalog hashes independently rechecked.

No broader image-accuracy, occupied-near128K, sustained native-tool workload or
installed deployment claim follows from this one frozen image/coding screen.

## Retained aggressive failures—not counted as wins

Every trial was separately declared. No failed/truncated position was replaced
inside an aggregate, no oracle was weakened and no output allowance was extended.

| Candidate | Actual result | Decision |
| --- | --- | --- |
| CPU20/MTP3/GPU-vision |8192-token output cap; partial65.289TPS/667.089prefill |Reject; no controls |
| CPU20/MTP2/GPU-vision |8192-token output cap; partial65.163TPS/651.122prefill |Reject; no controls |
| CPU17/MTP3/CPU-vision |Natural4894-token answer at70.843TPS/740.526prefill, but normalization oracle failed |Reject; vision not attempted; not a70TPS win |
| CPU16/MTP3/CPU-vision |Correct4744-token answer75.786TPS/759.314prefill, then image request crossed GPU reserve by about28MiB |Reject combined run; incomplete image result; no controls |
| CPU16/MTP2/CPU-vision |Four correct code replies and four correct real-image replies; all guards held |Complete matched74.030TPS winner |

The last MTP2 change was motivated by measured recurrent-state VRAM savings, not
an attempt to accept the prior text-only75.79TPS while ignoring the image failure.

## Commands and private receipts

No-load declaration/inspection (executions above are completed, not retry commands):

```powershell
$case = "$root\benchmarks\2026-11-08\2026-11-08_000308_843037_cpu24-noop-code-vision-predeclaration\vision-case-predeclared.json"
& $py -B "$source\scripts\benchmarks\cybertiel_prefill_predeclare.py" `
  --u512-cpu-layers 16 --mtp 2 --vision-cpu --vision-case $case
& $py -B "$source\scripts\benchmarks\cybertiel_ubatch_screen.py" `
  --matched-cpu26-t16-b12-min1024-none-rebar --pageable-cpu-ubatch256 `
  --u512-cpu-layers 16 --u512-mtp 2 --u512-vision-cpu --vision-case $case
```

Focused candidate identity, protected capabilities, required real-image/backend
gates, filtering and positional pooling checks passed. Existing coverage was
extended rather than adding a separate test framework. Independent raw-result
assertions verified all four coding/eight request identities, all four image
qualifications, exact worker retirement, rates and live installed-file hashes.
`git diff --check` passed.

Private root:`D:\Codex\strata\benchmarks\2026-11-08\`.

- Complete winner:
  `2026-11-08_111728_519180_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-u512_cpu16_mtp2_cpuvision`.
- Immutable `summary.json` SHA256:
  `48704836409e7bf699d0d22b8b11f2e4227b58f39efef682147e17b7f8f11ca0`.
- Winner no-spawn declaration:
  `2026-11-08_111716_u512_cpu16_mtp2_cpuvision-candidate-first-predeclaration`.
- CPU20/MTP3 failure:
  `2026-11-08_105147_782655_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-u512_cpu20`.
- CPU20/MTP2 failure:
  `2026-11-08_105702_352922_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-u512_cpu20_mtp2`.
- CPU17/CPU-vision oracle failure:
  `2026-11-08_110943_522957_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-u512_cpu17_cpuvision`.
- CPU16/MTP3 image reserve stop:
  `2026-11-08_111327_052176_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-u512_cpu16_cpuvision`.
- [Previous59.85TPS/542.57prefill winner](2026-11-08_cybertiel-prefill512-restored-ram-win.md).

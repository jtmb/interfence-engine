# CPU24/min1024 base-guard code and vision screen

Date: 2026-11-08, approximately 01:36 America/Toronto.

**Coding/retrieval and the predeclared vision assertion passed; actual native image
allocation was 1,075 tokens. This is one exploratory host-only run, not a speed
result, native-provider acceptance, sustained qualification, or Doom acceptance.**

## Treatment and guard policy

Candidate: `cpu24-v2-vision-min1024-baseguard-v2`. The additional candidate-only
18GiB available-RAM/29GiB commit admission gate was removed before this distinct
screen. The normal benchmark guards remained enabled: 8GiB startup/pre-resume
admission, 5GiB live early stop, 4GiB hard RAM/commit floors, 1GiB dedicated-VRAM
reserve, shared-GPU growth, paging, native errors, telemetry, process ownership and
retirement. The bounded callback was 180 seconds. No resource guard fired.

The pinned CyberTiel UD-Q4_K_XL integrated-MTP model and BF16 vision projector,
131072 context, Q8 target/draft caches, MTP3, eight threads, batch512/ubatch128 and
sampler remained fixed. Gate/up experts for layers0–23 were on CPU; down projections
remained on GPU; operation offload was disabled. Relative to the exact CPU24/no-op
control, the only image-treatment addition was `--image-min-tokens 1024`. The
clarified v2 coding request, 186-record registry, original image, visual question,
reference and verifier were retained unchanged. Installed profile/catalog/defaults
were not changed.

## Outcomes

- Coding naturally stopped after 89.25s (TTFT 27.375s), with 8,538 prompt and
  3,340 completion tokens. The frozen 600-case/large-endpoint oracle and all3
  ordered context-key retrieval checks passed.
- The original five-field menu/HUD assertion passed on the same predeclared image.
  The visual request naturally stopped after 29.625s (TTFT 27.0s), with 10,237
  prompt and149 completion tokens.
- Native log evidence for that visual request—not warmup or total prompt tokens—
  verified one complete single-image encode/sampler task and1,075 actual image
  tokens (512+512+51), above the1024 minimum.
- Coding rates were312.15 prompt and53.96 generated tokens/s. Generated-rate
  measurements include reasoning. This is one unpaired run; the rates are not a
  matched comparison or a claimed speedup.
- Minimum host available RAM was11.59GiB; minimum commit headroom was27.61GiB.
  The run, model, action worker and telemetry worker retired cleanly. The manifest
  records `eligible_for_promotion:false` and `matched_screen_complete:false`.

This qualifies only the narrow frozen code/retrieval and image-budget correctness
checks for this screen. It does not establish broad vision capability, a persistent
profile change, service integration, sustained resource safety or gameplay. The
separate later native CyberTiel Low request was stopped by the unchanged shared-GPU
growth guard before any Virtual Xbox call; see the
[Doom-path guard-stop report](2026-11-08_cybertiel-doom-cpu24-guard-stop.md).

Private evidence root:
`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_013620_231966_cybertiel-cpu24-v2-vision-min1024-baseguard-code-vision-host-screen`.
Summary SHA256:
`54ee44840d5b644894700777900b114b30f676c9c58c4f3742ac720f54511d8a`.

No speed candidate is accepted. Do not infer improvement from these single-run
rates or from the image-token qualification.

# Retained visual-grounding audit and image-token-floor declaration

Date: 2026-11-08, 00:40 America/Toronto. **Offline CPU work only; no inference.**

## Audited failure

The [admitted capacity screen](2026-11-08_cybertiel-capacity-admission.md) passed
the frozen coding oracle/retrieval, then failed selected-menu-row recognition.
This audit preserves that failure, reference and original image without edits.

Checks against the saved request and original visual helper established:

- Decoded request data-URL bytes equal both retained image copies and the original
  private fixture:640x360 PNG, SHA256
  `6bcaa7a4bf205462eba13def261f2bafc11813fc0761156ff8591a11bd0fd4a8`.
- The full visual request equals the original recipe: exact v2 coding request,
  generated final code answer, original visual question and unchanged image.
  No failed visual reply or private reference was included as model context.
- The unchanged visual verifier still rejects the saved reply. Only
  `selected_menu_item` differs; the other four fields match. Reinspection of the
  pinned PNG confirms the marker aligns with the reference row, not the reported
  row. The saved reasoning explicitly mislocates the marker: not merely a JSON typo.
- The reply stopped naturally after210 generated tokens, below the8192 cap.
  Client/native token counts match; visual and coding request IDs are distinct.
  No truncation, stale/replaced image or transport mismatch was found.

## New evidence from the native log

The actual image encode is logged as:

```text
decoding image batch 1/1, n_tokens_batch = 220
```

The same run's encoder initialization also warns that grounding needs at least
1024 image tokens and identifies `--image-min-tokens 1024` as an accuracy option.
These are retained backend observations, not proof of root cause. Total visual
request prompt tokens9382 must not be confused with the220 image-token count.

The source image is legible on parent inspection, but the model's actual image
representation is lower-budget than the backend's stated grounding recommendation.
That supports one concrete image-budget hypothesis without injecting an answer.
The exact-image reference is not weakened to accommodate the wrong selected row.

## One selected candidate, declaration only

ID: **`cpu24-v2-vision-min1024-v1`**.
Source: `scripts/benchmarks/cybertiel_visual_resolution_candidate.py`.

The declaration helper requires the exact audited CPU24/no-op-offload plan and
returns a deep copy with only **`--image-min-tokens 1024`** added. It hash-checks
the resulting plan and rejects modified controls or double application. No model,
network call, runner selector or default change is implemented by this helper.

Canonical plan hashes (sorted keys, compact JSON):

```text
control:   c1977467beb00153e9f8791036ad1f3a4600403c33eaea3024fa934500545da9
candidate: 1e5189d3d86f4570dc091c78d114400e9368a5605aa0f793d674c19f7896fb73
```

The prompt and PNG are **unchanged**: no expected label, coordinates, crop,
annotation, relative-row hint or private answer is added. A prompt-alignment draft
was superseded before declaration/inference after the encoder warning and actual
220-token count were found. No prompt treatment is selected or enabled.

Keep UD-Q4_K_XL weights, matched BF16 projector, CPUgate/up24, ubatch128,
no-op-offload,131072 context, Q8 target/draft caches, MTP3, eight threads, sampler,
thinking/template effort and8192 output cap. Keep all186 registry records and
the exact v2 code request. The original visual question is SHA256
`e8338d6c64c30bedf41cea184b2bfd143dfe8968349df5501b96faa3f0dcf4a4`.
The original reference/verifier and image-max settings are not changed.

All existing guards remain, including18GiB RAM/29GiB commit initial and pre-resume
capacity checks,8GiB underlying admission,5GiB live stop, hard floors, GPU reserve,
shared/paging/error/telemetry stops and exact ownership/retirement. Retain90s
startup and the180s **shared** code-before-vision callback. No automatic cleanup,
retries or gameplay; no weakening admission to make a larger image budget fit.

Before later inference: integrate narrowly, CPU-test exact scope, then allow only
one fresh bounded load if both capacity checks pass. Coding must pass the same
frozen oracle/retrieval/natural-stop/native-metadata gates before vision. For the
actual single image, require native evidence of at least1024 visual tokens;
setting a flag alone does not prove the treatment took effect. Missing evidence
is unqualified, not a pass. Retain every failure/skipped phase and original source.

Tradeoffs: a floor can upscale source-derived pixels but adds no source detail.
It may increase preprocessing, prefill, occupied context, GPU/RAM demand and
latency, and may still fail grounding or hit a guard. This is an unexecuted
quality/capacity hypothesis, not an efficiency gain or capability qualification.
Any future matched comparison must keep request bytes and capacity policy fixed;
one repaired image would not establish broad vision or gameplay competence.

## Evidence and verification

Private root under `D:\Codex\strata\benchmarks\2026-11-08\`:
`2026-11-08_004017_651455_visual-grounding-audit-min1024-predeclaration`.
It retains `audit.json`, `candidate-predeclared.json`, the exact proposed runtime
plan and focused CPU-check log;15556bytes, below the256KiB audit estimate.
Original request/image/answer/reasoning/log/reference hashes are recorded rather
than duplicating those witnesses.

Audit SHA256:
`49b2712a1dd4c47a99797f40dfb94269c3ad610bfd1ab9c39095e37d2824afa8`.
Candidate declaration SHA256:
`706a6d863dfbb69a8bd8f7d02f3657d511ed802f8738d91ec81859a499660101`.

The focused CPU check passed: only the one reviewed option changes, original plan
is unmodified, modified input/double application are refused. Retained native
metadata/image transport, frozen verifier rejection, installed profile/catalog and
oracle hashes were verified offline. No inference/GPU/TV/voice action occurred.
Candidate executions: **zero**. Host integration: **not enabled**.

The previous visual failure remains failed. No matched speedup, vision qualification,
sustained-resource acceptance or Doom completion is established.

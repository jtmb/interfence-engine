# CyberTiel:ubatch512 improves prefill and retains/improves decode

Date:2026-11-08, America/Toronto. **Complete fresh B/A/A/B prefill-phase screen
passed:** prefill456.640→542.565tokens/s (**+18.82%**) and reasoning-inclusive
decode57.624→59.845tokens/s (**+3.85%**). All four answers passed the unchanged
600-case coding oracle, ordered retrieval, natural stop, exact request identity,
native batch/workspace evidence, resource guards and exact worker retirement.
No installed profile/catalog was promoted or changed.

## Exact matched treatment

Control:the qualified CPU26 gate/up,16 decode/12 batch workers, MTP3, ReBAR,
pageable CPU intermediates, allocated weights, batch512/ubatch256 configuration.
Candidate: **only target ubatch256→512**, with logical batch512 unchanged.

Both use the same pinned CyberTiel UD-Q4_K_XL GGUF, every expert and unchanged
placement, integrated MTP, context131072, Q8 target/draft caches, BF16 projector
and image floor1024, sampler, thinking mode, exact V2 prompt and8192 output cap.
The same existing private loader runtime is used in every position; original
CPU/Vulkan DLLs and all other runtime files are unchanged. Model SHA256:
`0bbcf3cc9be4c976bad20e641baf629dad9c178d39ebdc9cd72129179943c06a`.

The default8GiB startup RAM/commit,5GiB live physical/commit,1GiB dedicated-GPU
reserve, shared-growth/paging/error/telemetry/ownership checks and180s inference
bound stayed active. No lower RAM floor, output-cap extension or quant reduction.

## Every position

Each fresh request had8538 actual prompt tokens, zero reused/cached prompt tokens,
and a different native request ID. The four outputs completed naturally.

| Position | Arm | Load s | TTFT s | Prefill tok/s | Decode tok/s | Output tokens | Request wall s |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Candidate512 |17.282 |15.484 |551.745 |60.019 |4523 |90.828 |
| 2 | Control256 |17.297 |18.828 |454.527 |57.419 |7535 |150.047 |
| 3 | Control256 |15.703 |18.625 |458.773 |57.816 |7535 |148.938 |
| 4 | Candidate512 |15.453 |16.031 |533.685 |59.647 |4523 |91.843 |

Fresh paired prefill gains:+21.39%/+16.33%; decode:+4.54%/+3.18%.
Independent pooling from raw counts/milliseconds confirmed:

| Metric | Control256 | Candidate512 |
| --- | ---: | ---: |
| Pooled prefill tok/s |456.639992 |542.565220 |
| Pooled reasoning-inclusive decode tok/s |57.624293 |59.845399 |
| Mean request wall s |149.4925 |91.3355 |

Candidate outputs are shorter4523-token complete replies versus7535 for control.
Do not attribute all lower task wall time to per-token speed, or describe these
rates as final-code-only TPS. The differing generated text/acceptance patterns
limit claims of a universal decode gain; correctness passed independently.
Native MTP work was real:4632draft/2978accepted per candidate answer versus
8031/4857 per control. No thinking or speculation was disabled.

The predeclared phase2 gate required>=5% pooled/paired-geometric prefill, faster
prefill in both pairs and no pooled/paired-geometric decode regression. It passed
(`prefill_phase_screen_met:true`). The3.85% decode increase is not relabeled as a
new>=5% phase1 TPS qualification. All four positions—not a fastest repeat—are used.

## Host conditions, memory and retained failures

The owner explicitly restored host headroom and resumed work. Read-only Windows
checks found22.120GiB available, then22.551GiB before the512 declaration, versus
8.692GiB at the earlier aligned384 startup stop. The fresh512 declaration added
an operational>=20GiB available check before creation; it did not weaken any
existing guard. The agent performed no cache reclaim, process termination,
driver/pagefile/clock or global-memory setting change. Do not infer which manual
action the owner used to restore memory.

Across all four successful positions:

- Minimum available physical RAM:15,042,011,136bytes.
- Minimum commit headroom:21,946,023,936bytes.
- Peak dedicated GPU:18,428,268,544bytes.
- Peak shared GPU:85,979,136bytes.
- Native target batch512 in every arm; ubatch512/256/256/512 as declared.
- Pageable `CPU` compute buffers, not `Vulkan_Host` compute buffers, confirmed.
- Backend, action and telemetry workers all positively retired per position.
- Installed profile/catalog hashes unchanged throughout the comparison.

The earlier low-RAM512 and aligned384 stops remain intact, not overwritten or
resumed. A fresh aligned384 run after RAM restoration loaded and stayed within
guards, but hit the unchanged8192 output cap. Its partial501.746prefill/58.673decode
rates were rejected, not counted as a win; no controls were spent on that failure.
The successful512 comparison was separately declared under restored headroom.

The restored-host fresh control itself ran faster than the older56.00/400.44
measurement. Therefore this report attributes only the **fresh matched**
+3.85% decode/+18.82% prefill gains to the512 treatment; it does not add gains
across different host conditions or claim the entire historical difference.

## Scope and reproducibility

This closes the host-only phase2 screen, not occupied-near128K, native-provider
integration, visual/Doom acceptance or installed-profile promotion. Context
capacity stays131072, but these prompts occupied8538 tokens. Preserve the original
56TPS result and all failed/partial witnesses. Do not rerun a completed passing
comparison merely for reassurance or silently deploy its private settings.

No-load command for inspecting the selected candidate:

```powershell
& $py -B "$source\scripts\benchmarks\cybertiel_ubatch_screen.py" `
  --matched-cpu26-t16-b12-min1024-none-rebar --pageable-cpu-ubatch256 --prefill-ubatch512
```

Focused identity/protected-setting, batch-evidence, filtering and B/A/A/B pooling
checks were already passing and reused unchanged. Additional independent raw
result assertions checked every quality/identity/retirement gate and recomputed
pooled TPS. `git diff --check` passed. No new build, downloaded weights or broad
test sweep was needed.

Private root:`D:\Codex\strata\benchmarks\2026-11-08\`.

- Successful512 comparison:
  `2026-11-08_100903_641541_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-prefill512`.
- Its immutable `summary.json` SHA256:
  `27d367a4e14101167969bd06b16aaec2ccab6f07b6939b1a35cd86c9063fc011`.
- No-spawn declaration and host-restoration receipt:
  `2026-11-08_100841_prefill512-candidate-first-predeclaration`.
- Rejected restored-RAM aligned384 attempt:
  `2026-11-08_100455_936527_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-prefill_aligned384`.
- Its separate declaration:
  `2026-11-08_100426_prefill_aligned384-candidate-first-predeclaration`.
- [Earlier prefill failures and RAM blocker](2026-11-08_cybertiel-prefill-screens.md).

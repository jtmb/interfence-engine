# CyberTiel 70 TPS and prompt-cache recovery - 2026-11-13

> Follow-up, 2026-11-14: the installed profile loaded and returned two correct
> cached/uncached replies with ChatGPT open, but observed decode was 38.95/41.36
> tok/s on a different functional workload. Its proactive RAM-residency capability
> declaration is missing. The rates below are historical observations, not a
> current-condition performance guarantee or complete RAM-adaptation qualification.
> See `docs/operations/2026-11-14-cybertiel-current-condition-test.md`.

> Later 2026-11-14: the versioned adaptive profile now has verified mapped loading,
> same-PID RAM recovery and scoped native coding/independent-checker success.
> Strict final formatting, VRAM recovery and sustained matched70–75tok/s remain
> open; see `docs/operations/2026-11-14-adaptive-ram-live.md`. The driver language
> below is the historical claim, not an isolated sole-cause proof; the old C: disk
> blocker is stale. Do not repeat driver/power/MTP-off experiments from this record.

## Result

The regression was the **GPU driver**, not the engine, model or cache flags.
The host was running AMD display driver `31.0.14000.58004` (2022). Installing the
available `26.6.1` Adrenalin package through `pnputil` produced driver
`32.0.31019.2002` and restored Vulkan throughput.

Dense 9B Q8 control:

| Metric | Old driver | New driver |
| --- | ---: | ---: |
| Prefill | 1,441 tok/s | 2,649 tok/s |
| Decode | 39.8 tok/s | 72.25 tok/s |

CyberTiel now measures:

| Workload | TTFT | Prefill | Decode | Cache |
| --- | ---: | ---: | ---: | ---: |
| Coding 8K, 412 output | 12.795 s | 630.7 tok/s | **73.57 tok/s** | cold |
| Cache 15K cold | 24.347 s | 616.7 tok/s | 64.9 tok/s | 180 |
| Cache 15K identical repeat | **0.073 s** | 54.9 tok/s over 4 tokens | 64.52 tok/s | **15,191** |

The warm repeat reused 15,191 tokens and evaluated only 4. These numbers were
measured with the ChatGPT desktop app open, through the installed managed
identity, and the model retired cleanly.

## Installed recipe

`cpu16-u256-mtp3-t10-cache-v1`

- CPU gate/up layers 0-15 (CPU16), ubatch 256, batch 512
- Threads 10 / batch threads 10
- MTP draft maximum 3, draft ubatch 32
- `--cache-ram 4096`, `--ctx-checkpoints 8`
- Load mode `none`, 131072 context, Q8 target and draft KV
- Profile:
  `profiles/cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-v1.json`
- Profile SHA256:
  `cf01631f246b036192bc5be6af8817685d9ed783d40da3cbb5253c3f95b21ad3`

## Why the driver

The old driver exposed only two coherent host-visible device-local Vulkan memory
types (2 and 6) and lacked the newer `matrix cores`, `bf16` and cooperative-matrix
capabilities. The historical accepted run's plan recorded four eligible memory
types (2, 6, 10, 14). With the new driver, `vulkaninfo` reports bf16 and
`KHR_coopmat`, and the same engine/model jumps to the rates above.

## Bounded evidence

- Candidate matrix (old driver): CPU18 51.8 tok/s, CPU17 56.8, CPU16 64.3-65.2.
- Candidate matrix (new driver): CPU16/u256/MTP3/threads8 70.14-70.45, threads10
  **70.45-73.57**, threads12 68.15.
- MTP off was 15.17 tok/s; MTP3 is the draft-depth setting that closes the gap.
- MTP3 is a draft-only change; target sampling, weights, experts, context, KV
  precision and vision placement are unchanged. Draft maximum 3 deviates from
  the earlier plan's maximum 2; with MTP2 the best measured decode was 65.16.
- `evidence/manual` and `implementation/newdriver-installed.json` hold the raw
  rows.

## Runtime changes

- `scripts/runtime/cybertiel_model.py`: new managed identity and finite
  candidate helpers.
- `scripts/runtime/benchmark_service.py`: per-job protocol metadata + native
  metrics.
- `scripts/runtime/benchmark_registry.py`: raw timing/cache fields.
- `scripts/benchmarks/cybertiel_regression_replay.py`: finite guarded replay.
- Live catalog now points at the t10 profile; controller-source hashes and the
  `deploy/` snapshot were refreshed.

## Remaining limits

- The UI benchmark suite could not run because C: remains below its unchanged
  15 GiB admission floor (the driver install consumed several GiB). Manual
  installed verification is the evidence here.
- The profile is at the VRAM edge: peak dedicated ~19.5-20.4 GB, reserve ~1 GiB.
  Opening large GPU apps may make loads fail closed; no guard was relaxed.
- Driver rollback: the previous 2022 package remains in the driver store
  (`oem52.inf`); `pnputil` can restore it if needed.

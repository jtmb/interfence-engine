> **Superseded 2026-11-13.** The production identity is now
> `cpu16-u256-mtp3-t10-cache-v1`, measured at24.347 s cold ->0.073 s warm on the
> 15K prompt, with73.57 tok/s coding decode after the GPU-driver fix. The
> measurements below remain historical evidence.

# Prompt cache enabled for CyberTiel - 2026-11-12

## Result

A new managed identity, `cpu16-mtp2-cpuvision-cache-v1`, enables hybrid/recurrent
prompt reuse on the accepted CPU-vision / CPU16-MTP2 profile:

```
--cache-ram 4096
--ctx-checkpoints 8
```

Everything else is unchanged: UD-Q4_K_XL, all experts, 131072 context, Q8 K/V,
batch/ubatch512, threads16/12, MTP2, CPU vision, sampling, 200 MB emergencies,
telemetry/ownership/retirement guards and GPU placement.

Measured on a real loaded model, 7,995-token prompt, one output token:

| Request | Wall | Prompt eval | Cached tokens |
| --- | ---: | ---: | ---: |
| First, total prefill | 30.331 s | 30,276.58 ms / 7,995 | 3,764 → 7,991 staged |
| Identical second turn | **0.150 s** | **109.71 ms / 4** | **7,991** |

A distinct 8,595-token prompt behaved the same: 28.302 s cold, **0.165 s** warm
with 8,591 cached tokens. The second turn is **0.5%** of the first. The server
restored a 62.813 MiB context checkpoint at position 7,991 and evaluated only the
4 new tokens.

## Tuning trials

| Variant | Cold 7,995-token wall | Warm identical wall |
| --- | ---: | ---: |
| mmap, ubatch512, checkpoints8 | 30.331 s | 0.150 s |
| none, ubatch512, checkpoints8 | 25.2 s | 0.155 s |
| none, ubatch1024, checkpoints8 | 23.406 s | 0.159 s |
| none, ubatch2048, checkpoints8 | 23.386 s | 0.152 s |
| none, ubatch512, checkpoints0 | 25.2 s | 25.0 s (no reuse) |

`none` is faster than mmap. Ubatch1024 gains ~7% cold;1024 and2048 are equal.
Context checkpoints are required for reuse: with0, the second identical turn did
not cache. Threads-batch16 was slightly slower than12.

Final installed identity is `cpu16-mtp2-cpuvision-cache-none-v1` with one extra
CPU gate/up layer (layers0-16, CPU17), ubatch512, load-mode none, cache4096 and
checkpoints8. CPU17 frees ~288MiB of VRAM so the unchanged 1GiB benchmark reserve
passes; ubatch1024 was faster but failed that reserve.

## Benchmark UI coverage (completed)

A model-agnostic suite `prompt-cache-v1` is registered, visible in the app's
Benchmarks tab, and completed end-to-end for CyberTiel:

| Case | TTFT | Prefill | Output | Correct |
| --- | ---: | ---: | ---: | :---: |
| Cold turn | **76.578 s** | 198.63 tok/s | 15 | yes |
| Identical turn | **0.157 s** | 31.25 tok/s over 4 new tokens | 15 | yes |

Same 15,198-token prompt, `cache_prompt=true`, 2/2 samples completed, aggregate
accuracy1.0, model retired. Cold-to-warm TTFT speedup is **488x** (0.2% wall).
The generic aggregate view averages the two turns (38.37s / 114.94 tok/s), so use
the per-case rows: the suite's purpose is exposing cold vs cached turns.

Job: `D:\Codex\strata\benchmarks\2026-11-12\2026-11-12_135342_app-benchmark-916e0dd4`.
Peak dedicated20,186,345,472 of21,458,059,264 total, above the1GiB reserve.
No guard was relaxed and no sample was fabricated. Earlier CPU16 attempts failed
that reserve; CPU17 is the smallest placement change that passes while keeping
weights/context/KV/MTP/cache intact.

## Important limitation: cold prefill is slower than the accepted screen

The accepted 775.2 tok/s prefill is **not reproduced**. Cold prefill now measures
about 264-350 tok/s at 7-8.6K tokens even with `--load-mode none`. The accepted
775 run used the same argv, placement, load mode, bytes, ubatch512 and threads.
Prompt content, cache flags, ubatch and threads were tested; none explains the
remaining ~2x gap. It is not a model/quant/context change.

So the change fixes "re-reads the whole conversation between turns" but makes the
first uncached prompt slower than that earlier host screen. Do not claim 775 tok/s
or ejection prevention from this result.

The cache also uses host RAM as states accumulate; 4 GiB is a limit, not a
preallocation. Observed checkpoint size is 62.813 MiB each. Memory guards were not
weakened.

## Implementation

- `cybertiel_model.py` adds only `MANAGED_CACHE`. Historical identities
  `cpu16-mtp2-cpuvision-v1` and `cpu26-mtp3-gpuvision-v1` remain at cache 0.
- The pageable-plan check now skips its legacy CPU26 expected-plan comparison for
  already field-validated managed identities; no unknown plan is admitted.
- Catalog CyberTiel points to
  `profiles/cybertiel35b-q4xl-mtp-cpuvision-cache-v1.json`.
- The guarded control profile, its SHA-256 pin, and all benchmark predeclarations
  are unchanged.

## Verification

- **425 CPU passes / one deliberate skip** (426 scheduled), including the new suite tests.
- 211 protected inputs unchanged; 3 intentionally changed: `models.json`,
  `controller-source.json`, `cybertiel_model.py`. Additive reconciliation records
  old and new hashes; no historical receipt was rewritten.
- 25 deployed modules match the updated descriptor; runtime DLLs unchanged.
- Controller idle/unloaded, no private 19082 listener; original model failure
  retained.
- Backups: `cybertiel_model.py.before-cache-20261112`,
  `models.json.before-cache-enable-20261112`,
  `cybertiel35b-q4xl-mtp-guarded.json.before-cache-20261112`.

Private evidence: `D:\Codex\strata\model-setup\2026-11-12-prompt-cache-v1`.

## Next

The cache win is real; the cold-prefill regression is the next target. Compare the
same profile with private `none` CPU weight loading against file-backed `mmap` at
7-9K and 30K prompt depths, measuring host commitment, prefill, cache-hit TTFT and
the unchanged guards. Then decide whether the memory tradeoff is acceptable.

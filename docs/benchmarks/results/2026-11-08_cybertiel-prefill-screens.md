# CyberTiel prefill screens:384 fits,512 and aligned384 stopped

Date:2026-11-08, America/Toronto. **The initial screens below did not qualify a
prefill upgrade.** They retained the56.00TPS CPU26/MTP3/ReBAR/pageable256 control.
Every trial retains the
same UD-Q4_K_XL GGUF, all experts, context131072, Q8 target/draft caches, sampler,
fixed request/output allowance,16 decode/12 batch workers and original runtime
libraries. No installed profile/catalog or memory guard was changed.

**Later result:** the owner restored host RAM and explicitly resumed work. A
separately declared512 comparison then completed all four positions with
+18.82% prefill and+3.85% decode in fresh matched pairs. This supersedes the
earlier pending/blocker state without rewriting any failures below.
[Completed restored-RAM result](2026-11-08_cybertiel-prefill512-restored-ram-win.md).

## Completed fresh first pair:ubatch384 versus256

| Position | Batch/ubatch | Prefill tok/s | Decode tok/s | Output tokens | TTFT s | Request wall s |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 candidate |512/384 |430.4725 |56.5192 |5444 |19.875 |116.172 |
| 2 control |512/256 |427.4352 |56.0017 |7535 |20.000 |154.531 |

Both8538-token fresh prompts completed naturally and passed the unchanged600-case
coding oracle, ordered retrieval and exact predeclared request checks. Actual
native target microbatches384/256 and pageable CPU compute buffers were confirmed.
Both backends and all started action/telemetry workers retired; installed files
were unchanged. The shorter candidate output is disclosed, not counted as a
wall-time-derived TPS improvement. Rates include reasoning, not final-code TPS.

First-pair prefill gain **+0.7106%**, decode **+0.9241%**. The candidate cleared its
historical pilot filters but missed the predeclared5% fresh-pair prefill gate, so
positions3–4 were not spent. There is no two-pair aggregate or qualified upgrade.
Do not compare430.47 directly with the older400.44 rate and call that a matched
gain: the fresh control was already427.44.

Candidate minimum available RAM6.873GiB; peak dedicated GPU20,233,146,368bytes and
shared203,104,256bytes. Its target GPU/CPU compute buffers were150.00/114.66MiB,
versus104.10/76.53MiB for256. Startup was18.359s versus17.547s for control.

## Distinct follow-ups and retained failures

| Trial | Mechanism | Actual result |
| --- | --- | --- |
| Batch512/ubatch512 | One full physical batch instead of384+128 | Loaded17.828s; stopped during prefill at the unchanged5GiB RAM floor; no complete answer or fresh controls |
| Batch768/ubatch384 | Two full384 microbatches, preserving the smaller384 workspace | Stopped during model loading before readiness; no inference/action worker started and no timing/correctness result |

Source at pinned `abb76ab380c7f3f731e365a859fb4cc64e939bb8` explains the alignment
experiment: `src/llama-memory-hybrid.cpp:90` calls `split_equal`; with a single
sequence, `src/llama-batch.cpp:682–710` fills up to the physical microbatch limit.
Thus512/384 still needs384+128 for a full logical batch, while768/384 avoids that
recurring128-token tail. The batch change is not a cache/context/quant reduction.

The512 target allocated200.00MiB GPU/152.79MiB CPU compute buffers. Its native
partial prompt progress was faster early on, but **partial progress before a
resource stop is not an accepted prefill rate**. Minimum available RAM fell to
5,352,591,360bytes (4.985GiB). Backend/action/telemetry retirement all passed.

Aligned384 started with only8.692GiB available versus15.549/15.609GiB in the
successful384/control pair and15.628GiB in the512 trial. It stopped at
5,280,919,552bytes (4.918GiB), before readiness. Backend and the started telemetry
worker retired; no action worker was started. The failed result remains intact.
These observations do not prove the aligned configuration itself cannot fit under
the earlier host conditions.

## Concrete remaining blocker

A subsequent read-only Windows snapshot found31.927GiB total,8.575GiB available,
and `vmmemWSL`11.158GiB resident. Linux reported substantial file cache; the
snapshot does not establish ownership of that cache or authorize its global
reclamation. No workloads, VMs, services or caches were stopped/cleared, and no
pagefile/driver/global memory policy was changed. Do not repeat a stopped trial
unchanged under the same pressure or weaken the5GiB guard to obtain a number.

The owner subsequently approved a one-time WSL clean-file-cache reclaim without
process termination or file deletion. The single attempted command used
`sudo -n /usr/bin/python3` to write only `1` to `/proc/sys/vm/drop_caches`; sudo
returned **`interactive authentication is required`**, exit1, before Python ran.
No cache was reclaimed. Do not retry through another privilege path or request
the owner's password in chat. The owner can run `sudo sysctl -w vm.drop_caches=1`
in Ubuntu WSL, or restore host RAM manually; then verify Windows headroom before
any fresh load. Any later trial must be separately declared with the
changed admission conditions, never resumed into these incomplete comparisons.
Near128K occupancy, native-provider integration and installed promotion remain
separate gates; these inputs occupied8538 prompt tokens, not128K.

## Reproducible no-load commands

The runner defaults to planning, never loading. The three executions above are
spent; these commands describe their declarations, not permission to replay them.

```powershell
& $py -B "$source\scripts\benchmarks\cybertiel_prefill_predeclare.py" --ubatch 384
& $py -B "$source\scripts\benchmarks\cybertiel_prefill_predeclare.py" --ubatch 512
& $py -B "$source\scripts\benchmarks\cybertiel_prefill_predeclare.py" --ubatch 384 --batch 768
# Runner selectors, after --matched-cpu26-t16-b12-min1024-none-rebar --pageable-cpu-ubatch256:
# --prefill-ubatch384 / --prefill-ubatch512 / --prefill-aligned384
```

Focused candidate identity, protected-setting, native batch evidence, first-pair
filters and positional pooling checks passed. `git diff --check` passed. Tests
do not replace the real results or close the faster-prefill objective.

Private root:`D:\Codex\strata\benchmarks\2026-11-08\`.

- 384:`2026-11-08_073849_181640_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-prefill384`.
- 512:`2026-11-08_074727_252451_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-prefill512`.
- Aligned384:`2026-11-08_075139_800365_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-prefill_aligned384`.
- No-spawn declarations:`2026-11-08_073819_prefill384-candidate-first-predeclaration`,
 `2026-11-08_074700_prefill512-candidate-first-predeclaration`,
 `2026-11-08_075126_prefill_aligned384-candidate-first-predeclaration`.

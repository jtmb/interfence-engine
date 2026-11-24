# CyberTiel regression implementation outcome - 2026-11-12

## Outcome

**Guard-blocked.** The unchanged current profile and the historical CPU16 profile
both abort under the existing benchmark shared-GPU growth guard before any
request completes. A CPU18 candidate completes and stays under the guard, but it
has no matched completed control, so it is a headroom observation, not a
qualified speed improvement.

No production profile was changed. The current CPU17 / cache 4096 / checkpoints 8
profile remains installed. The controller is stopped, the model is unloaded and
there are no listeners on 8082, 19082 or 19083.

## Implementation status

| Item | Status |
| --- | --- |
| C1 per-job protocol metadata | implemented in `benchmark_service.py` |
| C2 native timing/cache fields and versioned metrics | implemented in `benchmark_registry.py` and `benchmark_service.py` |
| C3 finite regression candidates and verifier/runtime support | implemented in `cybertiel_model.py` |
| C4 replay driver | implemented in `scripts/benchmarks/cybertiel_regression_replay.py` |
| C5 Vulkan heap/type observation | implemented in `cybertiel_model.py` |
| C6 focused synthetic tests | implemented in `scripts/checks/test_cybertiel_regression_replay.py` |
| C7 candidate activation | not applied; no candidate qualified |
| D0-D3 diagnostics | not implemented; conditional branch not reached |

### C1/C2

`BenchmarkManager.run` now records the per-job protocol (including `cache_prompt`)
rather than the global default. The adapter retains raw `timings`/`usage` fields:
`cache_n`, `prompt_n`, `prompt_ms`, `predicted_n`, `predicted_ms`,
`predicted_per_second`, `draft_n`, `draft_n_accepted`. `aggregate` adds
`metrics_version: 2`, `native_decode_steps` using `max(predicted_n - 1, 0)`,
`native_decode_seconds`, `native_decode_tps`, `native_prefill_tps`,
`cache_reused_tokens`, `cold_cases` and `warm_cases`, while preserving legacy
`raw_tps`.

### C3

`REGRESSION_CANDIDATES` declares finite children of reviewed managed parents:
`historical-8k`, `current-8k`, `current-12k`, cache aliases, `t12-b12`,
`t8-b12`, `t8-b8`, `u256`, `cpu16`, `cpu18`, `step2048`, `cache8192`.
`regression_candidate_plan` reconstructs the complete child from the base
identity and exactly one declared delta; unknown IDs, extra flags and changed
parents fail closed. `runtime_plan` and `verify_artifact` accept only the exact
reconstructed child.

### C4

`cybertiel_regression_replay.py` supports `declare`, `prepare-inputs`,
`schedule`, `run`, `run-all`, `evaluate`, `activate --validation-only`,
`finalize`, `ui` and `rollback`. Manual arms use the existing `guard.preflight`
and `guard.run_guard` on private port 19083 with `DiagnosticOwnership`, the
existing benchmark guard options and exact owned retirement. Unknown arms,
unsealed manifests and changed fixtures fail closed.

## Execution evidence

Run root:
`D:\Codex\strata\benchmarks\2026-11-12\cybertiel-regression-replay-20261112`
(copied under `implementation/`).

Manifest and inputs were declared and sealed before execution.

| Arm | Result | Detail |
| --- | --- | --- |
| `current-8k` (CPU17, cache 4096/8) | **failed** | `shared GPU growth hard limit`; growth 1,071,550,464 B vs 268,435,456 B limit; peak dedicated 19,621,539,840 B; no request completed |
| `historical-8k` (CPU16, cache 0/0) | **failed** | same guard; growth 1,071,550,464 B; peak dedicated 19,865,468,928 B; no request completed |
| `cpu18` (CPU18, cache 4096/8) | **completed** | 8,073 prompt tokens, 396 output tokens, TTFT 33.656 s, prefill 240.1 tok/s, decode 22.34 tok/s, ready 30.407 s, peak dedicated 20,303,839,232 B, peak shared 196,206,592 B, draft 217 accepted / 356 generated (60.96%) |

The CPU18 run retired cleanly. Its 396 output tokens are below the plan's
512-token decode threshold, so it cannot support a decode-gain claim. With the
control blocked, no paired comparison exists; the only defensible statement is
that CPU18 is guard-clean where CPU17/CPU16 are not.

The shared-growth violation is the same failure observed by the UI `speed-v1`
job (`1,236,783,104 B` peak shared). It is a benchmark-guard outcome, not a
measured throughput result.

## Validation and tests

Focused synthetic tests: **8/8 pass**, covering finite candidate deltas, unknown
candidate rejection, verifier rejection of mutation, native `N-1` metrics,
legacy `raw_tps` preservation, adapter timing/cache fields, sealed driver
declaration, unsealed-manifest refusal and rollback conflict refusal.

Full CPU suite: **438 scheduled, 436 passed, 2 skipped, 0 failures**. The skips
are the controller ownership mutex and the dataset guard because C: is below
15 GiB. Focused driver module: **8/8 pass**. No model or host work is performed
by the tests.

## Deviations and limits

- `prepare-inputs` uses deterministic frozen text and hashes; it does not perform
  tokenizer calibration against a live server. Actual prompt token counts are
  recorded from the engine response.
- The exact historical 8,348-byte/8,538-token fixture was not reconstructed;
  `historical-8k` uses the declared coding fixture and is therefore **ineligible
  for a historical-reproduction claim**.
- The UI phase was attempted after the manual arms. `prompt-cache-v1` failed
  admission on the unchanged 15 GiB C: floor (C: reported 15 GiB total free,
  below 16,106,127,360 B); no benchmark request started. The earlier passing UI
  cache job remains in `evidence/ui/`.
- `activate`/`finalize` implement the transaction shape but were not used because
  no candidate qualified. No catalog, profile, descriptor or deployment manifest
  was changed.
- D0-D3 diagnostics were not implemented; the unchanged-binary/config matrix did
  not produce a qualifying candidate that would justify them.
- No WSL shutdown or reboot was performed; the executor was not at an authorized
  idle boundary for terminating sessions.

## Recheck after freeing the C: floor

C: was below the unchanged 15 GiB admission floor (15,668,064,256 B free versus
16,106,127,360 B required). Removing unused VSCode/agent-browser temporary
directories raised it to 16,155,365,376 B, above the floor.

The same sealed replay was declared again under `...-recheck`:

| Arm | Result |
| --- | --- |
| `current-8k` (CPU17) | **failed** again on `shared GPU growth hard limit`; no request |
| UI `prompt-cache-v1` | admission passed, then **failed** on `shared GPU growth hard limit`; no request |

So the earlier UI failure was not only the C: floor. The current CPU17 profile
cannot pass the unchanged shared-GPU guard on this host condition, even with the
disk floor restored. CPU18 remains the only arm observed to pass.

No WSL shutdown or reboot was performed: this agent session is active inside
WSL, and the plan forbids terminating active sessions to manufacture the idle
boundary. The recheck evidence is under `implementation/recheck/`.

## Post-reboot replay

The host was rebooted and C: was raised above the 15 GiB floor
(16,162,168,832 B free). WSL was active because this executor session runs
inside it. The same sealed replay was declared under `...-postreboot`.

`current-8k` **failed again** on `shared GPU growth hard limit` with the same
1,071,550,464 B growth, peak dedicated 19,531,304,960 B and peak shared
1,262,145,536 B. Available RAM was 8,297,476,096 B, better than the pre-reboot
run, and still insufficient. The reboot therefore did not remove the blocker;
the spill is deterministic for CPU17 on this host/driver.

This shifts the leading explanation from transient WSL/reboot state toward a
placement/Vulkan allocation interaction: CPU18 avoids the spill (196 MB shared)
while CPU17 does not. No driver, allocation or guard change was attempted.

## Exact blocker

The unchanged 256 MiB shared-GPU growth guard trips during load for both the
current CPU17 profile and the historical CPU16 profile, with observed growth
1,071,550,464 B. CPU18 avoids the spill (196,206,592 B peak) but the control is
unavailable for a paired speed comparison.

## Required next action

Run the same sealed replay on a host condition with less shared-GPU growth:
free C: to the required floor, close GPU consumers, and perform the authorized
WSL-stop/reboot boundary. Then run `current-8k` and `historical-8k` first; only
if both complete should the thread/ubatch/checkpoint/cache arms and UI phases
run. Do not relax the guard or treat the CPU18 headroom observation as a speed
win.

## Evidence

- `implementation/manifest.json`
- `implementation/inputs.json`
- `implementation/results/current-8k.json`
- `implementation/results/historical-8k.json`
- `implementation/results/cpu18.json`
- `implementation/results/guard/*/result.json`
- `implementation/results/guard/cpu18/stderr.txt` (API-key line redacted)
- `implementation/evaluation.json`
- `implementation/ui-prompt-cache-v1.json` (blocked admission)

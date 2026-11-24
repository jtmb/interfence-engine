# CyberTiel benchmark runbook

This is a bounded, process-local benchmark mode, not an interactive profile
change or an accepted speed upgrade. It exposes only the allowlisted native
CyberTiel model and reuses the managed queue, authenticated port 8082, private
backend port 19082, ownership, telemetry and exact retirement path. Installed
catalog, profiles, credentials and unrelated routes remain unchanged.

Benchmark guards stay stricter than interactive CyberTiel use:

```text
extra_startup_reserve=True
require_dedicated_vram_reserve=True
limit_shared_gpu_growth=True
action_timeout=60..3600 seconds
```

The 5 GiB live RAM/commit stop, 4 GiB hard floors, 1 GiB dedicated GPU reserve,
shared-growth, paging, error, ownership and retirement checks remain enabled.
No guard is waived to obtain a result.

Verify without loading a model:

```powershell
& $py -B scripts/runtime/model_controller.py \
  --catalog "$root\models.json" \
  --initial-model cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp \
  --cybertiel-benchmark-seconds 900 --check-benchmark
```

Expected: `benchmark_configuration_verified_no_load`, `spawn_attempted:false`,
`state:not_started`, and the three guard switches enabled.

Benchmark runs must be separately predeclared, use fresh matched ordering and
stop after any failed answer. Accepted results include the complete schedule,
state, memory, error, cleanup/retirement and tradeoff evidence. The
[benchmark protocol](../benchmarks/protocol.md) and
[results index](../benchmarks/results/README.md) are authoritative. Do not
replay a completed comparison for reassurance or promote a retained failure.

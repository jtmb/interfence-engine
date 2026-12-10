# Deployment state snapshot

Tracked copy of the Strata control layer, taken from `D:\Codex\strata` and pinned
by hashes. This is what makes the repository an infrastructure-as-code source for
a wiped install.

- `runtime/cybertiel-native-allocation-d-2026-12-05/`: the 26 active controller
  modules (the 2026-12-05 deployment that resolves native allocation bundles
  under `D:\Codex\strata\native-allocation` instead of `H:`).
  `runtime/recovery-accounting-2026-11-10/` is the superseded previous snapshot,
  kept for history; the manifest no longer references it.
- `runtime/controller-source.json`: descriptor (owner + module hashes); the
  restore tool rewrites `directory` to the restored location
- `profiles/`: 27 profile files plus the `model-library-2026-11-09` set
- `model-setup/2026-11-09-agentic9b/profiles/`: catalog-referenced profiles that
  live outside `profiles/`
- `models.json`: 12-model catalog; weight paths stay external
- `launch/`: the live launch configuration and GPU hold state
- `manifest.json`: sha256 of every tracked deployment file
- `engine-source.json`: tree hashes of `../native/llama.cpp` (runtime)
  and `../native/workspace` (research/telemetry)

## Verify or refresh

```text
python -B scripts/runtime/snapshot_deployment.py --json   # read-only; exit 1 on drift
python -B scripts/runtime/snapshot_deployment.py --write  # refresh from live
```

Normal checks also compare repository files against the recorded manifest.
Only `--write` refreshes the deployment and metadata.

## Restore

```text
python -B scripts/runtime/restore_strata.py --target D:\Codex\strata
python -B scripts/runtime/restore_strata.py --target D:\Codex\strata --engine-source
python -B scripts/runtime/restore_strata.py --target D:\Codex\strata ^
  --engine-source --build-engine --build-dir D:\strata-engine-build ^
  --vulkan-sdk C:\VulkanSDK\1.x.y.z
```

The restore tool refuses a non-empty target unless `--allow-existing` is given,
verifies the snapshot before writing, and re-verifies module hashes afterwards.

## Not in this snapshot

Model weights, MTP/pack/control-vector assets, the installed control app, the
DPAPI API key, compiled binaries, build directories, credentials, logs, databases
and raw run evidence. See
`docs/operations/2026-11-12-recovery.md` for the full recovery matrix.

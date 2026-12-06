# Deployment state snapshot

Tracked copy of the Strata control layer, taken from `D:\Codex\strata` and pinned
by hashes. This is what makes the repository an infrastructure-as-code source for
a wiped install.

- `runtime/cybertiel-native-allocation-d-2026-12-05/`: 26 controller modules
  for the December 5 deployment. Native allocation bundles resolve under
  `D:\Codex\strata\native-allocation`. The previous
  `runtime/recovery-accounting-2026-11-10/` snapshot is retained for history.
- `runtime/controller-source.json`: descriptor (owner + module hashes); the
  restore tool rewrites `directory` to the restored location
- `profiles/`: controller profiles, including nine historical CyberTiel benchmark
  copies that still pin H: manifests and cannot load under the default D: root.
- `model-setup/2026-11-09-agentic9b/profiles/`: catalog-referenced profiles that
  live outside `profiles/`
- `models.json`: 12 interactive models and historical benchmark registrations;
  weight paths stay external.
- `launch/`: the live launch configuration and GPU hold state
- `manifest.json`: sha256 of every tracked deployment file
- `engine-source.json`: tree hashes of `../native/llama.cpp` (runtime)
  and `../native/workspace` (research/telemetry)

## Verify or refresh

```text
python -B scripts/runtime/snapshot_deployment.py --json   # read-only; exit 1 on drift
python -B scripts/runtime/snapshot_deployment.py --write  # refresh from live
```

The default check also compares the repository bytes against `manifest.json`.
Only `--write` refreshes the deployment and its manifests.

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

# H-drive deployment references: historical, not loadable

Inventory on 2026-12-06: **22 frozen profiles and one retired runtime module**
contain an H-drive path. No `/mnt/h` paths were found. The 11 public catalog
entries have present, matching profiles without an H-drive reference. The
current controller uses the D-drive allocation root.

All profiles listed below are under `deploy/profiles/`. Each retains the
original manifest path and fingerprint on purpose. For each pair, both
individual files have the same disposition. The manifest targets are relative
to the former `native-commit-v1` evidence directory.

| Profile file(s) | Former target | Disposition |
|---|---|---|
| `cybertiel-buffer-granularity256-v1.json` | `kv-priority-v1/model-v2/buffer-granularity-manifest-v1.json` | Historical benchmark |
| `cybertiel-buffer-packing-v1-candidate.json`, `cybertiel-buffer-packing-v1-control.json` | `kv-priority-v1/model-v2/buffer-packing-manifest-v1.json` | Historical benchmark |
| `cybertiel-cpu-projector-mmap-v1-candidate.json`, `cybertiel-cpu-projector-mmap-v1-control.json` | `cpu-vision-mapped-model-v1/runtime-manifest.json` | Historical benchmark |
| `cybertiel-cpu-projector-mmap-v2-candidate.json`, `cybertiel-cpu-projector-mmap-v2-control.json` | `cpu-vision-corrected-review-v2/runtime-manifest.draft.json` | Historical benchmark; draft bundle |
| `cybertiel-host-ram-v1-candidate.json`, `cybertiel-host-ram-v1-control.json` | `host-ram-integration-v1/runtime-manifest.json` | Historical benchmark; its replacement is separate work, not a drive-letter swap |
| `cybertiel-kv-priority-v1-candidate.json`, `cybertiel-kv-priority-v1-control.json` | `kv-priority-v1/model-v1/runtime-manifest.json` | Historical benchmark |
| `cybertiel-kv-priority-v2-candidate.json`, `cybertiel-kv-priority-v2-control.json` | `kv-priority-v1/model-v2/runtime-manifest.json` | Historical benchmark |
| `cybertiel-memory-policy-v1-candidate.json`, `cybertiel-memory-policy-v1-control.json` | `memory-policy-v1/runtime-manifest.json` | Historical benchmark |
| `cybertiel-gpu-timing-diagnostic-v1.json`, `cybertiel-openmp-wait-v1-candidate.json`, `cybertiel-openmp-wait-v1-control.json`, `cybertiel-sampler-backup-v1-candidate.json`, `cybertiel-sampler-backup-v1-control.json` | `sampler-backup-v1/runtime-bundle.json` | Historical diagnostic or benchmark |
| `cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-adaptive-commit-canary-v1.json` | `build-receipt-v5.json` | Historical, uncataloged experiment |
| `cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-adaptive-commit-original-shaders-v2.json` | `original-shaders-v1/build-receipt.json` | Historical, uncataloged experiment |

`deploy/runtime/recovery-accounting-2026-11-10/native_allocation_runtime.py`
is the one historical source file with the old root. The current controller
descriptor does not select it and the current deploy manifest does not restore it.

**Snapshot meaning:** 20 of the frozen profiles still have private benchmark
IDs, and all 22 are included as bytes in the snapshot. Restore still copies
these bytes; the historical label is not a catalog filter. Do not launch those
IDs or interpret restore as qualification. The current allocation loader
requires the manifest to be contained in its owned bundle root before checking
its size and reading the contents. A future replacement needs a new verified
bundle and must update the profile path, bundle fingerprint, catalog fingerprint,
and snapshot coherently. No frozen profiles were silently repointed to the
admission-only bundle.

The following read-only verification ran from the repository root:

```powershell
python -B -c "import json,sys; sys.path.insert(0,'scripts/runtime'); import snapshot_deployment as s; expected,drift=s.check(s.resolve_live(None)); pinned=json.loads(s.MANIFEST.read_text(encoding='utf-8'))['files']; mismatches=sorted(k for k in expected.keys() | pinned.keys() if expected.get(k)!=pinned.get(k)); print(json.dumps(dict(snapshot_files=len(expected),manifest_mismatches=mismatches,installed_drift=drift))); sys.exit(bool(mismatches or drift))"
```

Exit 0. Unedited output (`artifacts/checks/2026-12-06-h-drive-snapshot-match.log`):

```json
{"snapshot_files": 89, "manifest_mismatches": [], "installed_drift": []}
```

No H-drive manifest contents were read and no workload or installed file was
touched. `--json` on the current script rewrites snapshot metadata; when verifying
historical pins, use the read-only functions instead.

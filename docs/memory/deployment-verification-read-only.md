---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"deployment-verification-read-only","title":"Deployment verification reports drift without refreshing metadata","tags":["deploy","snapshot","verification"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["scripts/runtime/snapshot_deployment.py","scripts/checks/test_restore_strata.py","deploy/README.md"],"claims":[{"id":"verification-never-repins","type":"decision","status":"active","scope":"deployment-snapshot","evidence":["scripts/runtime/snapshot_deployment.py","scripts/checks/test_restore_strata.py","deploy/README.md"]}]}
---

Deployment verification is strictly read-only. Default and `--json` checks
compare the live install, the repository snapshot, and its recorded manifest.
Drift is reported with exit `1`, even if live and repository files match each
other but differ from the recorded fingerprints. `--json` changes output only.
Only explicit `--write` may refresh the snapshot and its metadata.

Before commit `8e895dd30b59bdcbaeec4e8f286ef4c26c5beaca`, verification called
`write_manifest()` unconditionally, silently recording new fingerprints for
dirty deployed files. The regression test checks that `manifest.json` and
`engine-source.json` retain their bytes and modification times during both a
clean default check and a `--json` check that reports drift.

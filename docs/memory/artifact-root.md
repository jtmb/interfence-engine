---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"artifact-root","title":"Disposable artifacts live in the repository artifacts folder","tags":["artifacts","storage","portability"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["scripts/runtime/artifact_root.py","artifacts/README.md","AGENTS.md","scripts/runtime/native_allocation_runtime.py"]}
---

Owner directive, 2026-11-24: artifacts go in an `artifacts` folder, and the
engine must not depend on an `H:` drive.

Every engine script that owns disposable output resolves the root through
`scripts/runtime/artifact_root.py`:

- `owned_root()` returns `<repository>/artifacts` and is overridable with
  `INTERFENCE_ARTIFACT_ROOT` for a one-off run or a test sandbox.
- `ensure_owned_root()` creates it before a storage-reserve check;
  `system_root()` replaces the hard-coded `C:` in those checks.
- Benchmark runners, native build helpers and verification fixtures refuse
  output outside that root.

Runtime dependencies are not disposable artifacts. `native_allocation_runtime`
resolves its own owned root from `STRATA_NATIVE_ALLOCATION_ROOT`, defaulting to
`D:\Codex\strata\native-allocation` (owner decision 2026-12-05), because the
installed runtime keeps private state on D: and must not be pointed at a
sweepable `artifacts/` directory.

`H:\AgentArtifacts\projects\veyra` and `/mnt/h/AgentArtifacts/projects/veyra`
survive only in dated evidence records (`docs/history/`, dated
`docs/operations/` notes) and frozen `deploy/` manifests. They are historical
records, never runtime paths. Do not reintroduce a drive-letter artifact root for
disposable output.

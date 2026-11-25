---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"artifact-root","title":"Disposable artifacts live in the repository artifacts folder","tags":["artifacts","storage","portability"],"kind":"decision","updated":"2026-11-24","verified":"2026-11-24","sources":["scripts/runtime/artifact_root.py","artifacts/README.md","AGENTS.md"]}
---

Owner directive, 2026-11-24: artifacts go in an `artifacts` folder, and the
engine must not depend on an `H:` drive.

Every engine script that owns output now resolves the root through
`scripts/runtime/artifact_root.py`:

- `owned_root()` returns `<repository>/artifacts` and is overridable with
  `INTERFENCE_ARTIFACT_ROOT` for a one-off run or a test sandbox.
- `ensure_owned_root()` creates it before a storage-reserve check;
  `system_root()` replaces the hard-coded `C:` in those checks.
- Benchmark runners, native build helpers, verification fixtures and
  `native_allocation_runtime.OWNED_ROOT` all refuse output outside that root.

`H:\AgentArtifacts\projects\veyra` and `/mnt/h/AgentArtifacts/projects/veyra`
survive only in dated evidence records (`docs/history/`, dated
`docs/operations/` notes) and the frozen `deploy/` manifests. They are
historical records, never runtime paths. Do not reintroduce a drive-letter
artifact root.

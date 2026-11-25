# artifacts/

Disposable build, benchmark and native-fixture output belongs here, inside the
repository checkout. `scripts/runtime/artifact_root.py` resolves this directory
and every engine script that owns output (benchmark runners, native build
helpers, verification fixtures) refuses to write outside it.

- Default: `<repository>/artifacts` — no drive letter, WSL mount or user profile
  is assumed.
- Override: set `INTERFENCE_ARTIFACT_ROOT` to an absolute path for a one-off run
  or a test sandbox.
- History: the engine previously staged this output on an `H:` drive through
  WSL (`/mnt/h/AgentArtifacts/projects/veyra`). Those paths remain only inside
  dated evidence records (`docs/history/`, dated `docs/operations/` notes and
  the frozen `deploy/` manifests) and are never read at runtime.

Nothing in this directory is tracked. Results worth keeping are summarized in
`docs/benchmarks/results/` as sanitized reports.

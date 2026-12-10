---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"native-workspace-anchor-containment","title":"Verify the native workspace trusted anchor and every ancestor before resolving or reading it","tags":["native-workspace","trust-boundary","junction-guard","path-containment","windows"],"kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","sources":["scripts/runtime/native_workspace_runtime.py","scripts/checks/test_native_workspace_runtime.py","artifacts/checks/2026-12-08_native-workspace-anchor-containment.log"],"claims":[{"id":"anchor-plain-before-resolve","type":"tested-lesson","status":"active","scope":"native-workspace","evidence":["scripts/checks/test_native_workspace_runtime.py","artifacts/checks/2026-12-08_native-workspace-anchor-containment.log"]}]}
---

`verified_bundle` calls `plain_root(OWNED_STAGE_ROOT)` before it resolves that
anchor or reads the manifest (scripts/runtime/native_workspace_runtime.py:112-116).
`plain_root` (lines 27-53) requires an absolute root, then `lstat`s the drive
anchor and every component in order, refusing a missing path, a non-directory,
a symlink, junction or any other reparse point. The order is the lesson:
resolving first would follow a redirected anchor and move the trust boundary
with it, so every later `contained_path` check would be measured against the
redirect target instead of the owned stage root.

`test_redirected_trusted_anchor_is_refused_before_resolve_or_read`
(scripts/checks/test_native_workspace_runtime.py:251-281) patches
`OWNED_STAGE_ROOT` with a junction, and with a junction child, pointing at a
temporary target holding a valid manifest and runtime tree. The call is refused
with "plain directory" and the counted open list stays empty, so the refusal
happens before any resolve or read.

The guard is a pre-use containment check in the owned root, not an atomic
promise against a concurrent writer there (the module records that limit at
`contained_path`).

Evidence: `artifacts/checks/2026-12-08_native-workspace-anchor-containment.log`
is a CPU-only receipt (no model, GPU, network or installed action) recording
`python -B scripts\checks\test_native_workspace_runtime.py -v` as 14 focused
tests, OK, exit 0, and `python -B scripts\checks\check_repository.py` exit 0.
Independent review (GPT-6 Sol) accepted the guard as reported in the
assignment; this note reuses the receipt and claims nothing beyond the focused
guard result.

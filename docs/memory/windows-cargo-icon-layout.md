---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"windows-cargo-icon-layout","title":"Cargo 1.100.1 nests the Windows build icon under the package name; resolve both exact layouts and fail closed","tags":["cargo","windows","build-icon","build-script","junction-guard"],"kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","sources":["build.ps1","docs/operations/2026-12-08-qwen4-stopped-inventory.md"],"claims":[{"id":"nested-cargo-icon-layout-fail-closed","type":"tested-lesson","status":"active","scope":"windows-packaging","evidence":["build.ps1","artifacts/checks/2026-12-08_mxe9j1el_build-only.log","artifacts/checks/2026-12-08_mxe9j1el-final_build-only.log","docs/operations/2026-12-08-qwen4-stopped-inventory.md"]}]}
---

Cargo 1.100.1 on Windows writes a build script's output to
`release\build\interfence-engine\<hash>\out\`, nesting the package directory
and a hash directory. The older layout was flat:
`release\build\interfence-engine-<hash>\out\`. A glob of the form
`interfence-engine-*\out\interfence-engine.ico` therefore matches nothing on the
new layout even though the release build succeeded: the isolated build compiled
in release and the old `build.ps1` then exited 1 with "Generated app icon is
missing; package not replaced."

`build.ps1` resolves both layouts anchored on the package's own exact name:
legacy directories must match `^interfence-engine-[0-9a-f]+$`, and the nested
form is an `interfence-engine` directory whose hex-named children hold
`out\interfence-engine.ico`. Every ancestor of a candidate is asserted to be a
real directory (no junction or other reparse point), each candidate must stay
contained in `release\build` and not be a reparse point, and zero candidates
fail closed before any packaged output is replaced. If both layouts hold
identical bytes the lexicographically first path is chosen deterministically;
different bytes throw "Generated app icon is ambiguous" instead of selecting a
stale candidate by timestamp. The same ancestor validation rejects a reparse
point in the target or install root's path before the optional toolchain
bootstrap or any package write.

Evidence: `artifacts/checks/2026-12-08_mxe9j1el_build-only.log` records the
old-glob failure (`EXIT=1`) with cargo 1.100.1 and the actual nested icon path;
`artifacts/checks/2026-12-08_mxe9j1el-final_build-only.log` records an isolated
package with the nested icon found, 7 install files, executable
`1083D52D…A059D`, and `CHILD_EXIT_STATUS=0`. The tracked app executable was
unchanged (`52C929E2…B46342F8`) in both. Independent review accepted the
packager scope only; no deployment, activation, native start or final app
behavior is claimed here. Focused root-guard, icon-resolver and bootstrap-order
harness logs are retained beside these; the operations record qualifies which
of those results predate the final revision, so they are not restated as final
proof.

---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"cold-boundary-candidate-stays-offline","title":"The rebuilt cold-boundary native bundle stays offline until the owner authorises an install","tags":["cybertiel","native-bundle","shader","authority"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-cybertiel-shader-provenance.md","docs/operations/2026-12-06-cybertiel-frozen-8k-live-control.md","AGENTS.md"]}
---

Decision recorded 2026-12-06: the rebuilt cold-boundary Vulkan candidate is an
offline artifact only. Its manifest is deliberately `UNQUALIFIED_NOT_INSTALLED`
(11 files, 69,514,752 bytes, fingerprint `f3af25cd…`), and the installed bundle
stays the admission-only `vulkan-host-commit-admission-v1`
(`b8dc8bc3…`, changed member `ggml-vulkan.dll`).

Why: installing a native runtime library is an activation, and this repository's
rules require activation and promotion to have their own authority; a refused or
unqualified target is never pushed through by another route. The owner has not
authorised installing unqualified native bytes, and a live 8K-then-12K run on the
installed bundle does not stand in for candidate qualification, because the
cold-boundary path is inactive there by construction.

What is established without installing anything: the shipped library matches
llama.cpp b11988 (`c8964471…`), the release tag resolves to
`abb76ab380c7f3f731e365a859fb4cc64e939bb8`, the Windows release workflow pins
SDK 1.4.357.0, and all 1,575 named shader modules built with that SDK's compiler
occur as exact bytes in the shipped DLL while the later compiler misses exactly
the 32 changed ones. Rebuilt member hashes are `b8badfcd…` (`ggml-vulkan.dll`) and
`72e093f6…` (`llama-common.dll`).

Do not install, splice or relabel the candidate, and do not cite the installed
bundle's live pair as candidate evidence.

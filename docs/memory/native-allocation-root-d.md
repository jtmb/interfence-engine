---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"native-allocation-root-d","title":"Native allocation bundles live under D: instead of H:","tags":["native-allocation","storage","cybertiel"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-cybertiel-shader-provenance.md","scripts/runtime/native_allocation_runtime.py"],"claims":[{"id":"owned-native-allocation-root","type":"decision","status":"active","scope":"native-allocation","evidence":["scripts/runtime/native_allocation_runtime.py"]},{"id":"release-compiler-offline-comparison","type":"observation","status":"active","scope":"native-allocation","evidence":["docs/operations/2026-12-06-cybertiel-shader-provenance.md"]}]}
---

Keep installed native allocation bundles under the owned root, not on `H:`.
`STRATA_NATIVE_ALLOCATION_ROOT` selects the root; its default is
`D:\Codex\strata\native-allocation`. The loader checks containment and the
manifest fingerprint. Keep `runtime-bundle.json` beside `runtime/` in the same
bundle directory.

The shipped Windows x64 Vulkan library matches official llama.cpp b11988
(commit `abb76ab380c7f3f731e365a859fb4cc64e939bb8`). With the same source,
generator and feature settings, the exact release compiler (SDK 1.4.357.0)
reproduced all 1,575 generated shader byte sequences in the official DLL.
The later compiler matched 1,543 and missed exactly 32. This is not a claim
of whole-DLL identity. Do not replay the earlier patch: its 32 replacement
names used only seven starting offsets, and 21 slices failed instruction validation.

The offline candidate rebuilds `ggml-vulkan.dll` and `llama-common.dll`.
The 1,341 uniquely occurring shader matches have the same physical order
in the candidate and official DLLs; the 234 output sequences that occur twice
leave actual symbol locations and order unverified. The candidate is not
qualified or installed, and the live 8K-to-12K test remains unrun. The installed
admission-only bundle is unchanged. A declared host-RAM flag is not proof of
enablement: the loader sets it only when the host-RAM adapter is selected and
`host_ram_admission` is true.

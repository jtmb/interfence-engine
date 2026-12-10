---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"physical-ram-pacing-gate-default-off","title":"The physical-RAM pacing gate stays default-off until a gate-enabled load is authorised","tags":["native-allocation","host-ram","admission-gate","cybertiel","authority"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-physical-ram-pacing-gate.md","native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp","scripts/checks/verify_physical_ram_pacing.py","docs/operations/2026-12-06-cybertiel-frozen-8k-live-control.md"]}
---

Decision recorded 2026-12-06 (reviewed, independent reviewer approved): the
default-off native physical-RAM pacing gate is KEPT DEFAULT-OFF. It was
qualified offline and deliberately NOT deployed.

Evidence: 12 synthetic and 5 real-telemetry cases plus a `scripts/checks`
wrapper. The fixture extracts the gate verbatim from
`native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp` and pins both the
gate function and `host-commit-admission.hpp`. It asserts the gate call
(line 164) precedes both `.allocateMemory(` calls (lines 218 and 235), so
pre-allocation pacing is provable without a model load.

The real-telemetry would-pace cases are drift-immune by construction: the floor
is `ullTotalPhys + 1 GiB` with a 64-byte charge, and Windows derives available
from the same physical page set as total, so the charge can never become
obtainable. An earlier fixture that used `available + 1 GiB` from a single stale
sample was non-deterministic and produced a false 17/17.

Why not deployed: the load path is unproven (probes call the gate directly; they
never exercise a real Vulkan allocation or the loader's real per-allocation
charge); no qualified host-RAM bundle exists; the existing working-set adapter
already handles physical residency after load; and keeping it off preserves
every guard at zero cost.

The live criterion is NOT exercised: a live CyberTiel load did run on
2026-12-06 under the owner's "load and qualify now" authorisation, but the gate
was not active and pressure never occurred (minimum 8.21 GiB available RAM and
15.49 GiB commit headroom against 200 MB floors). No authority exists for a
gate-ENABLED load under controlled pressure, and a deliberate memory hog is
forbidden.

Rollback if it is ever deployed: restore
`native_allocation.adapter = vulkan-host-commit-admission-v1` and
`manifest_sha256 = b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9`,
remove `host_ram_admission` / `STRATA_VK_HOST_RAM_ADMISSION`, and retire only the
owned backend at an idle boundary. The gate is not a saved setting;
`D:\Codex\strata\runtime\interactive-guard-settings.json` must never be edited to
enable or revert it.

Supporting record: `docs/operations/2026-12-06-physical-ram-pacing-gate.md`.

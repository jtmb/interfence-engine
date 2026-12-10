---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"memory-guards-residency-status-contract","title":"Memory guards separates saved loading, physical RAM adaptation, and GPU admission","tags":["memory-guards","residency","native-app"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["scripts/runtime/interfence-engine/src/guards.rs","scripts/runtime/guarded_qwen_backend.py","docs/operations/2026-12-06-residency-app-status.md"],"claims":[{"id":"separate-and-label-residency-status","type":"decision","status":"active","scope":"memory-guards","evidence":["scripts/runtime/interfence-engine/src/guards.rs","scripts/runtime/guarded_qwen_backend.py","docs/operations/2026-12-06-residency-app-status.md"]}]}
---

The native app's Memory guards page reads the shared controller's load record,
not the separate official engine. Show the saved weight-loading choice
(`saved_mode`, with `original_mode` then `requested_mode` as fallbacks)
separately from `effective_mode`. A load can report saved `none` and effective
`mmap`; this does not mean the saved profile changed.

Show physical RAM adapter support, enablement, and whether a cap is active as
separate facts. Missing adapter telemetry means **Unknown**, not **Unsupported**;
show explicit unavailability reasons when reported. On stopped or unloaded
loads, retained RAM measurements are historical: **Inactive · last load only**
and **Last observed working-set cap**. An OS-default working set has no adapter cap.

GPU request admission has its own state and headroom target for new requests.
It does not change the GPU reserve used to load a model and does not establish
physical RAM adaptation.

The focused windowless test and native offscreen capture with synthetic
controller records verify the source renderer, not live activation. The
installed app binary was unchanged by this work.

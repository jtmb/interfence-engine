---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"cybertiel-fixed-gpu-placement","title":"CyberTiel adapts request admission, not GPU weight placement","tags":["cybertiel","gpu","residency"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-cybertiel-vram-limit.md","scripts/runtime/residency_policy.py"],"claims":[{"id":"admission-is-not-placement","type":"decision","status":"active","scope":"cybertiel","evidence":["docs/operations/2026-12-06-cybertiel-vram-limit.md","scripts/runtime/residency_policy.py"]}]}
---

Keep GPU weight placement fixed for the current CyberTiel controller and profile.
The controller may delay new requests or adjust their GPU headroom target within
configured limits. It does not release or refill weights, resize the context,
or change placement or active requests (`live_gpu_layer_resize: false`).

Adapter-wide memory counters and the separate host RAM working-set control do
not establish GPU weight movement. Do not claim recovery without a reviewed
migration mechanism and same-process evidence of model weight release and
refill, correct inference afterward, and intact guards.

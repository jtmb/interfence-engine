---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"interactive-load-fallback-guard-invariant","title":"Interactive load fallback selects one verified recipe and never retries after refusal","tags":["interactive-load","fallback","memory-guards"],"kind":"tested-lesson","updated":"2026-12-06","verified":"2026-12-06","sources":["scripts/runtime/interactive_load_fallback.py","scripts/runtime/qwen36_allocation_guard.py","docs/operations/2026-12-06-ram-fallback-selection.md","docs/operations/2026-12-06-copied-ram-control.md"],"claims":[{"id":"single-guarded-selection","type":"tested-lesson","status":"active","scope":"interactive-load","evidence":["scripts/runtime/interactive_load_fallback.py","scripts/runtime/qwen36_allocation_guard.py","docs/operations/2026-12-06-ram-fallback-selection.md","docs/operations/2026-12-06-copied-ram-control.md"]}]}
---

An opted-in interactive load verifies both exact recipes before choosing one:
copied if fresh host RAM and Windows commit headroom meet both copied limits,
otherwise mapped if both mapped limits are met. The routing sample reserves
nothing. Keep saved guard floors intact and recheck fresh headroom against the
selected limits as well as the saved admission floors before backend ownership
and immediately before resuming the child. Refusal ends the request without
retrying the other recipe; retire any suspended child without resuming it.

Only an explicitly reviewed copied recipe may attach RAM working-set control,
and only after native health passes, process ownership is reverified, and the
owned log confirms the exact native loader record for `load_mode = none`.
The flag or a generic message is not proof. With no confirmation at readiness,
continue without the adapter; do not wait or attach later. Mapped-read handling
and saved emergency stops remain unchanged.

Independent offline review accepted the source behavior; six fallback and 77
allocation-guard tests passed. Production cutoffs and live activation remain
unqualified.

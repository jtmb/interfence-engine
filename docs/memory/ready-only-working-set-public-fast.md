---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"ready-only-working-set-public-fast","title":"The public fast identity may declare the ready-only working set control but never a startup cap","tags":["cybertiel","allocation","working-set","memory-guards"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["scripts/runtime/cybertiel_model.py","scripts/runtime/physical_residency.py","scripts/runtime/qwen36_allocation_guard.py","scripts/checks/test_allocation_adapters.py","docs/operations/2026-12-06-fast-recipe-selected.md"]}
---

The public fast identity `cpu16-u256-mtp3-t10-cache-v1` (`MANAGED_FASTEST`) may
declare `windows-pageable-working-set-ready-only-v1` through the profile field
`copied_working_set_adapter`. `managed_profile(identity, *,
copied_working_set=False)` and `managed_candidate_plan(identity, *,
copied_working_set=False)` refuse the declaration for every other identity, and
`runtime_plan(config, model, port)` accepts only the exact declared profile; a
wrong or null value is refused. The retained profile declares nothing and is
unchanged.

For the copied identity `create_physical_residency` and
`startup_residency_window` return `None`, and
`ReadyCopiedWorkingSetControl.prepare_start` raises, so no startup cap is
possible. Attachment happens only after native health, the exact
`load_tensors: ... (load_mode = none)` record, a reviewed copied allocation
record and an owner re-check.

Supporting record: `docs/operations/2026-12-06-fast-recipe-selected.md`.

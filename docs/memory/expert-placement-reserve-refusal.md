---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"expert-placement-reserve-refusal","title":"The expert placement apply boundary refuses non-fitting diagnostics and counts saved CPU experts against RAM","tags":["expert-placement","memory-guards","ram-reserve","engine-lifecycle"],"kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","sources":["scripts/runtime/expert_placement.py","artifacts/checks/2026-12-08_expert-placement-reserve.log"],"origin":"tested-lesson","claims":[{"id":"prepare-refuses-before-copy","type":"tested-lesson","status":"active","scope":"engine-lifecycle","evidence":["scripts/runtime/expert_placement.py","artifacts/checks/2026-12-08_expert-placement-reserve.log"]},{"id":"saved-experts-count-against-ram-reserve","type":"tested-lesson","status":"active","scope":"engine-lifecycle","evidence":["scripts/runtime/expert_placement.py","artifacts/checks/2026-12-08_expert-placement-reserve.log"]}]}
---

`choose` stays pure and diagnostic. It can return a decision that does not fit:
`fits_gpu_reserve=False` when even the reviewed maximum cannot leave the GPU
reserve free, or `fits_ram_reserve=False` when the saved CPU experts plus the
RAM reserve exceed available RAM. It raises for an invalid bound, not for an
unmet reserve, so the projections and reason stay available for reporting.

`prepare` is the apply boundary (scripts/runtime/expert_placement.py:250-291).
Before any copy or argv change it validates the whole decision against the saved
recipe: `fits_gpu_reserve` must be exactly `True` (not truthy), `free_gpu_bytes`,
`reserve_bytes` and `moved_bytes` must be exact integers, the GPU reserve is
re-derived from the plan's declared `static_gpu_bytes_at_saved`, and the RAM
reserve is re-checked. A refused decision raises `ValueError`, and the saved
plan is neither transformed nor mutated.

Saved CPU experts count toward the RAM reserve. `fit_plan` subtracts the saved
prefix's own expert bytes from `available_ram` before calling `choose`, so
`free_ram_bytes` is what remains after the saved placement; a fit needs
`moved(chosen) <= free_ram_bytes - ram_reserve_bytes`. A saved placement that
alone consumes the reserve is refused rather than extended.

Evidence: artifacts/checks/2026-12-08_expert-placement-reserve.log lines 49-74.
The pre-fix regression run (tests added first, source still at the old pin)
failed with `ValueError not raised` for the unmet-GPU-reserve,
maximum-extension, saved-CPU-RAM and prepare-refusal cases, and `choose` raised
`KeyError: 'fits_ram_reserve'`; the final source passed 17 focused tests
(exit 0) and `check_repository.py` (exit 0, `failures: []`). Independent review
(GPT-6 Sol) accepted the reserve fix as recorded in
docs/operations/2026-12-08-engine-lifecycle-controls.md. This is an offline
source-level result: it makes no live, qualification, bundle, calibration or
completeness claim, and no weights, GPU, service or network were used.

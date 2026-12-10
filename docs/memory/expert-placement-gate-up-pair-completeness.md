---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"expert-placement-gate-up-pair-completeness","title":"A gate/up expert layer is placeable only with both tensors, and duplicate GGUF tensor names are refused","tags":["expert-placement","gguf","tensor-integrity","engine-lifecycle"],"kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","sources":["scripts/runtime/expert_placement.py","artifacts/checks/2026-12-08_expert-placement-pair-completeness.log","artifacts/checks/2026-12-08_expert-placement-pair-completeness-focused.log","artifacts/checks/2026-12-08_expert-placement-pair-completeness-full-cpu.log"],"origin":"tested-lesson","claims":[{"id":"complete-pair-before-fit","type":"tested-lesson","status":"active","scope":"engine-lifecycle","evidence":["scripts/runtime/expert_placement.py","artifacts/checks/2026-12-08_expert-placement-pair-completeness.log"]},{"id":"duplicate-tensor-name-refused","type":"tested-lesson","status":"active","scope":"engine-lifecycle","evidence":["scripts/runtime/expert_placement.py","artifacts/checks/2026-12-08_expert-placement-pair-completeness.log"]}]}
---

The placement unit is a complete `ffn_gate_exps`/`ffn_up_exps` pair for a layer,
not the layer number. `_cached_layer_bytes` used to add any matched gate or up
tensor into one per-layer total, and `choose` only checked that the layer key
existed, so a layer carrying one side was accepted as complete and the
projection used only the extent that was present
(scripts/runtime/expert_placement.py:142-161, 342-349). The probe does not show
that a nonexistent side ought to have been placed, and its observed moved bytes
were 0, not an understated value; what it shows is that a one-sided layer cannot
be treated as a pair total. The code now records gate and up separately and
raises before any fit or copy unless every observed expert layer has both sides
(lines 151-158). The pair is the unit because a layer key is not proof that its
bytes are a usable pair.

`gguf_tensor_bytes` used a dict for the tensor table, so a repeated GGUF tensor
name silently overwrote the earlier extent (last one won) before any pair was
summed. It now refuses a duplicate name (lines 135-137): a repeated name cannot
prove a complete pair even when both sides appear present.

Evidence: artifacts/checks/2026-12-08_expert-placement-pair-completeness.log.
With the regression tests added first and the source unchanged, the run was
`Ran 20 tests, FAILED (failures=2), exit 1` for the incomplete-pair and
duplicate-name cases; the pre-fix probe accepted the one-sided layer 0 at 64
bytes with 0 moved bytes and collapsed the duplicate up tensor to one extent.
The log reports the post-fix run as `Ran 20 tests ... OK, exit 0`, and
`check_repository.py` exit 0 with `failures: []`.

Limits: this is an offline source-level result on synthetic GGUF fixtures; no
model weights, GPU, service, network or installed action was used. The focused
receipt artifacts/checks/2026-12-08_expert-placement-pair-completeness-focused.log
records `Ran 20 tests ... OK` (exit 0), and the full CPU receipt
artifacts/checks/2026-12-08_expert-placement-pair-completeness-full-cpu.log
records `Ran 842 tests`, `OK (skipped=33)` and `EXIT: 0`. Independent re-review
is still pending (the earlier review found the implementation consistent but
did not accept delivery), and the tests were not re-run for this note. This
note claims no ACCEPT and no live or placement qualification.

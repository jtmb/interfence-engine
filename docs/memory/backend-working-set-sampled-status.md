---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"backend-working-set-sampled-status","title":"Backend working-set status admits one fresh sample of the exact active backend","tags":["memory-guards","working-set","residency","native-app"],"kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","sources":["scripts/runtime/guarded_qwen_backend.py","scripts/runtime/interfence-engine/src/engines_ui.rs","scripts/checks/test_guarded_qwen_backend.py"],"origin":"tested-lesson","claims":[{"id":"exact-active-backend-only","type":"tested-lesson","status":"active","scope":"memory-guards","evidence":["scripts/checks/test_guarded_qwen_backend.py","scripts/runtime/interfence-engine/src/engines_ui.rs"]},{"id":"display-expires-from-refresh-clock","type":"tested-lesson","status":"active","scope":"memory-guards","evidence":["scripts/runtime/interfence-engine/src/engines_ui.rs"]},{"id":"one-sampled-working-set","type":"tested-lesson","status":"active","scope":"memory-guards","evidence":["scripts/runtime/interfence-engine/src/engines_ui.rs","scripts/checks/test_guarded_qwen_backend.py"]}]}
---

The controller publishes `load_memory_guard.working_set_observation` as one
sampled moment of the exact Job-owned backend process. It is admitted only while
that process is active, the live PID matches the identity recorded at admission,
and the monotonic sample age is within the guard's 1 s staleness limit
(`guard.MAX_AGE`). A finished process, a wrong recorded PID, an invalid value or
a missing sample is refused with a reason and no byte value; it is never shown
as current.

The native Engines page expires the sample with its own refresh clock: it adds
the time elapsed since the status document arrived to the reported sample age,
and omits the row once that exceeds the smaller of the controller's declared
maximum and 1 s. It shows the row only for a verified controller in a steady
loaded state (no transition, not retiring), labelled "Backend process working
set · last controller sample" with exact bytes and display age. The document's
process identity and refusal reason are not rendered on the card.

That label means one sampled working set of the backend: not the controller's or
supervisor's own memory, not a host-wide total, not the working-set cap or RAM
target, not VRAM, and not memory retained from a released or retired load (the
separate last-load fields keep their own historical labels). Missing, refused or
malformed evidence stays unavailable rather than being attributed to an engine.

The related note `memory-guards-residency-status-contract` keeps its historical
distinction between saved loading, physical-RAM adaptation and GPU admission;
this note adds the working-set sample contract without changing it.

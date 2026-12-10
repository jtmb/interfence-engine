---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"residency-and-managed-history-fail-closed","title":"Residency needs an exact loaded boolean, and the next load needs the exact resolved revision","tags":["model-controller","residency","profile-revisions","fail-closed"],"kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","sources":["scripts/runtime/model_controller.py","scripts/runtime/editable_model_profiles.py","scripts/checks/test_model_controller.py"],"claims":[{"id":"exact-loaded-state-before-side-effects","type":"tested-lesson","status":"active","scope":"model-controller","evidence":["scripts/runtime/model_controller.py","scripts/checks/test_model_controller.py"]},{"id":"whole-history-before-current","type":"tested-lesson","status":"active","scope":"profile-revisions","evidence":["scripts/runtime/editable_model_profiles.py","scripts/checks/test_model_controller.py"]}]}
---

A selected or prepared backend may still be unloaded, and the `Idle` sentinel's
`poll()` returns `None` just like a live process, so `Idle.poll()` alone is
ambiguous and never establishes residency. For a matching selected model with a
live-looking process, `Controller.resident()` reads `_loaded_flag()`: only a
real JSON boolean `loaded` counts. A missing, null, numeric, string or
malformed status, or an unreachable backend, yields `None`, and `None` is
treated as resident; only an explicit `false` can prove no engine is loaded.

In the reviewed same-model preparation path, `Controller.select()` compares the
prepared pin (the exact resolved `(model, profile_sha256)`) against the
backend's selected model and live process. When a changed resolution makes the
pin differ, it reads the same exact boolean before any stop or start: `None`
raises `Busy` and preserves the prepared profile; `true` leaves a loaded
backend untouched; `false` retires it and prepares the newly resolved revision
for the next explicit load. That path therefore never loads a stale prepared
config after a same-model save or revert, and it never hot-modifies a loaded
backend; it is a guarantee of this reviewed path, not a blanket description of
every backend lifecycle.

Managed history is validated as a whole before the current revision is used:
every digest in the per-model history must still be retained in that model's
own revision namespace. A valid, retained current revision does not excuse an
unretained or foreign older digest; reads, the effective entry, save/revert and
the next load all fail closed with `ProfileEditConflict`.

Related: [Profile revisions publish atomically with a hard link and never replace existing bytes](immutable-model-profile-revisions.md).

Recorded evidence (reused from the accepted run; no new checks were rerun for
this revision): the focused CPU-only test module passed (48 tests, OK, exit 0)
and the repository check passed (exit 0); the two targeted regression tests
failed against the unfixed source.

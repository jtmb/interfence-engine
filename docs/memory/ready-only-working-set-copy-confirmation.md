---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"ready-only-working-set-copy-confirmation","title":"Ready-only working-set control needs unambiguous copy confirmation for each load","kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","tags":["memory-guards","working-set","allocation","native-loader"],"sources":["scripts/runtime/native_log_observer.py","scripts/runtime/qwen36_allocation_guard.py","scripts/checks/test_qwen36_allocation_guard.py"],"origin":"tested-lesson","claims":[{"id":"per-load-unambiguous-copy-confirmation","type":"tested-lesson","status":"active","scope":"memory-guards","evidence":["scripts/runtime/native_log_observer.py","scripts/runtime/qwen36_allocation_guard.py","scripts/checks/test_qwen36_allocation_guard.py"]}]}
---

At native readiness, the copied working-set control needs at least one complete
`load_tensors` line with `load_mode = none` in that load's own log and no
complete record resolving to a different mode. An empty poll does not clear
valid confirmation; a fresh observer starts unconfirmed. A complete
contradiction permanently disqualifies confirmation for that load, even if a
later line says `none`. Without confirmation, the backend stays ready without
the control.

The old observer retained a positive copy match independently of conflicting
mode evidence; the last-mode summary could also hide an earlier conflict in
the same read. The fix checks all complete mode records and remembers a
conflict for the life of the observer. The baseline already passed the
empty-poll case.

Offline evidence: `scripts/runtime/native_log_observer.py:18–30,47–71` and
`scripts/checks/test_qwen36_allocation_guard.py:814–900`, working tree based on
`ef1badf7a5e568c26ecc137fefb0cd6b2d9fba9a`, observer SHA-256
`4600c8f52b69bcdcb75a15a891026cb05d5a0587eb636393b0733db0660d8c09`.
The receipt `artifacts/checks/2026-12-08_copied-loader-observer.log` records
three baseline subcases wrongly attempting attachment (exit 1); the corrected
two focused tests and three adjacent checks passed (both exits 0). No live
qualification.

Related: [public fast profile's ready-only control](ready-only-working-set-public-fast.md)
and [sampled backend working-set status](backend-working-set-sampled-status.md).

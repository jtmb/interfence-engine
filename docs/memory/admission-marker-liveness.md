---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"admission-marker-liveness","title":"Admission marker file existence is not a live admission","tags":["guard","admission","idle-preflight"],"kind":"tested-lesson","updated":"2026-12-06","verified":"2026-12-06","sources":["scripts/checks/verify_host_ram_candidate.py","scripts/checks/test_host_ram_admission.py","scripts/runtime/guarded_qwen_backend.py","docs/operations/2026-12-06-cybertiel-host-ram-comparison.md"],"claims":[{"id":"marker-liveness","type":"tested-lesson","status":"active","scope":"idle-preflight","evidence":["scripts/checks/test_host_ram_admission.py","docs/operations/2026-12-06-cybertiel-host-ram-comparison.md"]}]}
---

An admission record is a fail-closed ledger entry, not a lock. The idle
preflight refuses only while the record is not positively retired or while
its recorded process still exists with the recorded creation time; a retired
record whose process is gone does not block, and a live matching PID always
does. Malformed, unreadable or oversized records remain refusals. Do not
decide liveness from file existence, and preserve the record rather than
moving or deleting it. Port and process refusals stay independent and are
never weakened.

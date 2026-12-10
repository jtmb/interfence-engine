---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"immutable-model-profile-revisions","title":"Profile revisions publish atomically with a hard link and never replace existing bytes","tags":["model-profile","revision-store","immutability","atomicity"],"kind":"tested-lesson","updated":"2026-12-08","verified":"2026-12-08","sources":["scripts/runtime/model_profile_versions.py","scripts/checks/test_model_profile_versions.py"],"claims":[{"id":"hard-link-create-if-absent","type":"tested-lesson","status":"active","scope":"profile-revisions","evidence":["scripts/runtime/model_profile_versions.py","scripts/checks/test_model_profile_versions.py"]}]}
---

A profile revision is published with an atomic create-if-absent hard link
(`os.link`) of an fsynced temporary file, never with `os.replace`. The first
publisher wins: when the target already exists, its bytes are read back and
accepted only if they hash to the same lowercase SHA-256 digest; a conflicting
winner raises `ProfileCorruption`. A filesystem or hard-link failure raises
`ProfileVersionError` and leaves no temporary or partial revision behind.

`save` requires a callable validator. The pinned current revision must already
be retained, the validator receives the exact candidate bytes, and any validator
exception or an exact `False` result refuses with `ProfileValidationError` and
publishes nothing. The original revision is never rewritten, and `restore`
returns its original bytes exactly.

The module does not implement the controller or catalog (active pin,
serialization, conflict handling), any UI, trusted-root enforcement or an active
history gate; those stay caller-owned integration preconditions. Recorded
evidence: the focused Python test module passed (exit 0, 10 tests) and the
repository check passed (exit 0).

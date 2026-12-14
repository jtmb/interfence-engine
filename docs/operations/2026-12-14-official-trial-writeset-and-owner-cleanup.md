# Official Qwen4 trial: selective write-set path and managed cleanup proposal

Status 2026-12-14: **offline tool and design proposal only.** No live trial
write set was captured, no installed file was changed, nothing was launched or
stopped, and no live authorization is requested or granted here. The official
Qwen4 stopped-to-loaded trial remains NON-RUNNABLE until the cleanup route below
is separately approved, implemented and demonstrated, an owned idle boundary is
verified, and a distinct live authorization is given.

## Selective write-set capture and restore (offline tool)

`scripts/runtime/official_trial_writeset.py` is a stdlib-only, non-executing
helper for the prospective rollback boundary in
`docs/operations/2026-12-08-engine-lifecycle-controls.md` ("Prospective rollback
boundary" and "Official Qwen4 stopped-to-loaded trial"). It does not discover
or pre-approve a write set, start or stop anything, import installed code, read
log text, or use the network.

Usage (only after a separate authorization for the actual targets and private
backup location):

```
python -B scripts/runtime/official_trial_writeset.py capture \
    --allowed-root <owned-runtime-root> \
    --backup-root <private-existing-dir-outside-repo-and-allowed-root> \
    --target <exact-file-target> [--target ...] \
    --log <exact-append-only-log> [--log ...] \
    --receipt <new-receipt.json>

python -B scripts/runtime/official_trial_writeset.py restore \
    --receipt <receipt.json> \
    --allowed-root <same-owned-runtime-root> \
    --backup-root <same-private-backup-root>
```

Capture rules:

- Every target must be an absolute plain path contained in the explicit
  `--allowed-root`; every ancestor is validated from the drive/share anchor down
  and links or Windows reparse points are refused. The allowed root and backup
  root must already exist as plain directories.
- The backup root must lie outside the allowed root and outside this repository.
  The receipt must lie outside the allowed root and must not already exist.
- File targets: present files are hashed and SHA-256/size recorded, copied to a
  newly created backup file with exclusive create, and the backup bytes are
  rehashed and compared before the receipt is written. Absent file targets are
  recorded as absent with no backup.
- Log targets are metadata only: presence and byte size, never content bytes,
  never a SHA-256 and never a backup. `log_content_read` is recorded as `false`.
- Duplicate targets, directories, missing ancestors, credential-looking filename
  parts (for example `token`, `secret`, `password`, `key`, `auth`, `api_key`,
  `.env`, `.pem`, `.key`, `.pfx`, `.p12`) are refused before any read or write.
  The filename check is a narrow heuristic, not a substitute for the operator
  never declaring credential targets.

Restore rules:

- The receipt, its exact tool/schema identity, the supplied allowed and backup
  roots, every target path, every backup hash and every log monotonicity check
  are preflighted before anything is mutated. A tampered backup or shrunk/
  disappeared log refuses the entire restore with no partial file change.
- Present file targets are restored from verified backup bytes through a
  sibling temporary file and replace, then rehashed and compared with the prior
  SHA-256 and size. Absent file targets are removed only when they are a plain
  regular file; they are verified absent afterwards. Restore never touches a
  directory, link or reparse point.
- Log targets are never truncated, rewritten, removed or restored. Restore
  requires current size to be at least the captured prior size and reports
  before/after sizes with `content_read: false`.

Stated limits:

- This is selective by construction. It proves only the declared targets it
  captured; it cannot detect or roll back an undeclared write. The authorized
  trial still needs its own observation that no path outside the declared set
  changed, and must refuse on an unexpected write.
- A private backup location is chosen only at execution time; none is selected
  or created here. Plain-path checks and hashing are point-in-time, not a claim
  of race-proof atomicity under a concurrent hostile writer.
- Restore returns each declared target to its exact prior bytes or absence; it
  is not a whole-root restore and does not cover the installed app.
- The tool does not perform process shutdown, memory measurement or 8083
  verification.

Evidence: `scripts/checks/test_official_trial_writeset.py` has 11 synthetic
cases covering present/absent capture and restore, metadata-only logs and
unchanged log bytes, shrunk-log preflight refusal with no partial restore,
credential-name refusal, outside/relative/duplicate/directory/missing-ancestor/
bad-root refusals, existing-receipt refusal, tampered-backup preflight refusal,
root/schema mismatch, absent target replaced by a directory, and a real
Windows junction or symlink refusal. 11 passed, exit 0
(`artifacts/checks/2026-12-14_official-trial-writeset-unittest.log`); the
documented repository check exited 0 with `failures: []`
(`artifacts/checks/2026-12-14_official-trial-writeset-repository-check.log`).
No installed or repository target was captured or restored.

## Proposed managed owner-scoped cleanup route (not implemented)

The current official start path spawns `cmd.exe /c <BAT>` hidden and discards
the child handle (`official.rs` `start_plan`); the app has no managed official
Stop, and the installed owner stop is not used because it can fall back to
unpinned leftover recovery. Stopping by process name or port and HTTP
`/v1/unload` are not supervisor cleanup. The following is a proposal for owner
decision, not current behaviour.

1. **Detached per-engine owner broker.** A small long-lived broker process,
   started and pinned by the app, owns one official engine instance. It is
   detached from the app's short-lived worker threads, so starting the engine
   does not depend on an app worker living; the app can close without killing
   the engine.
2. **Job Object containment.** The broker creates a Windows Job Object with
   kill-on-job-close and spawns the already-preflighted official launcher inside
   it. Every child in that engine tree belongs to the job. The broker keeps the
   job handle and the root process handle; it writes an ownership receipt under
   the owned runtime root recording broker identity, root PID/creation time,
   launcher/config/component pins, port 8083 binding and the declared receipt
   path.
3. **Verified stop only through the owned job handle.** App Stop sends an
   authenticated local request to the broker. The broker checks its own receipt
   and held handles, then terminates only its own job handle (no process-name
   search, no port-based kill, no global leftover sweep). It waits for exit and
   reports the exact result. The app then independently verifies positive 8083
   refusal, absence of the exact root identity and unchanged 8082/19082
   identities; memory release remains a separate measured observation.
4. **Crash and restart semantics.** If the broker exits or crashes, closing the
   job handle terminates the exact owned tree, so no unattributed leftover is
   left behind. If the broker is absent or the receipt cannot be verified, Stop
   refuses; it never falls back to unpinned cleanup. Foreign or pre-existing
   official engines are never stopped by this route and must be stopped by
   their own owner.
5. **Restart.** Restart is allowed only after verified Stop, positive refusal
   and separate memory evidence; it is not an automatic unload or a silent
   second engine.
6. **Receipt and write set.** Any broker receipt/lock path must be included in
   the declared write-set capture before the trial; a write outside that set
   refuses the trial. The broker binary itself must be hash-pinned and installed
   only with separate authorization.
7. **Integration slices after approval.** App-side spawn/control wiring, a
   pinned broker helper, UI Start/Stop/Restart rows, synthetic tests with dummy
   process trees and job containment, and then a separate live qualification.
   None is implemented or performed by this record.

Open design questions for the owner: whether to approve this broker/job design
or another owner-scoped route; where the broker lives and how its local control
channel authenticates; whether `strata_control`'s own supervisor stop can
provide a pinned instance-bound route without fallback instead; and whether
official Stop/Restart stays unavailable in the app (in which case the card's
"each engine can be started, observed and stopped" acceptance needs an owner
amendment). Live authorization is still a separate later decision after the
cleanup route and rollback capture are demonstrated.

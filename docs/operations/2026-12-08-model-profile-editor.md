# Model profile editor - accepted slices and official field survey (2026-12-08)

Card `mxe9j9oa-4-x7xk6i` (subtask of `mxbrk36f-0-xljnqe`), owner request
2026-12-08: "I need to be able to edit the models, how they load."

Documentation record only: no command was rerun for this page and no other file
was edited. It summarizes accepted evidence; it does not claim deployment, live
validation or a native UI beyond the stated scope.

**Status (latest).** The accepted native UI in source is the typed sampler:
temperature, top-p, top-k and repeat penalty, each shown only when the
controller declaration matches. All four controls are undeployed. The full
locked Cargo suite passed 131 tests, exit 0
(`artifacts/temp/engines-ui-working-set-full-cargo-test-20261208.log`); it ran
before later pending Restart edits and does not cover them. Independently
accepted backend validators cover top-p, integral top-k and repeat penalty, and
an accepted controller typed DTO covers multi-setting next-resolve/restore. No
installed declarations were made. An offline synthetic sampler fixture of save,
next-effective resolve and byte-for-byte revert passed independent re-review
(`RESULT: PASS`, `EXIT=0`); it is synthetic evidence only, not an installed
opt-in, a model load or live validation. There is no deployment or live
validation, and no other field is accepted.

## Accepted: immutable profile revision store (2026-12-08)

Source: `scripts/runtime/model_profile_versions.py`; tests
`scripts/checks/test_model_profile_versions.py`. Memory note:
[immutable profile revisions](../memory/immutable-model-profile-revisions.md)
(ID `immutable-model-profile-revisions`).

- A revision is published by an atomic create-if-absent hard link (`os.link`) of an
  fsynced temporary file, never `os.replace`.
- The first publisher wins. If the target already exists, its bytes are read back
  and accepted only when they hash to the same lowercase SHA-256 digest; a
  conflicting winner raises `ProfileCorruption`.
- A filesystem or hard-link failure raises `ProfileVersionError` and leaves no
  temporary or partial revision behind.
- `save` requires a callable validator. The pinned current revision must be
  retained, the validator receives the exact candidate bytes, and any validator
  exception or an exact `False` result refuses with `ProfileValidationError`,
  publishing nothing.
- The original revision is never rewritten; `restore` returns its original bytes
  exactly.

Independent Reviewer verdict: ACCEPT on the corrected slice only
(`model_profile_versions.py:174-187` creates without overwriting; tests `:82-122`
cover a competitor and unsupported hard links). Recorded evidence: focused Python
test module exit 0 (10 tests) and repository check exit 0 (failures []).

The revision module itself does not implement the controller or catalog, any UI,
trusted-root enforcement or an active history gate; those stay caller-owned
integration preconditions. The memory note records the no-overwrite and validation
behavior only, not integrated profile editing.

## Accepted: controller revision/history slice (2026-12-08)

- 28 focused controller tests, exit 0.
- They cover guards and independent per-model histories.
- No deployment and no live validation is claimed by this evidence.

## Accepted: native receipts (2026-12-08)

- 59 native release, locked tests, exit 0. Log:
  `artifacts/temp/cargo-test-2026-12-08-receipts.log`.
- The receipts are exact and complete with eight fields, including pending intent
  binding.
- No deployment and no live validation is claimed by this evidence.

## Accepted: opt-in temperature adapter (2026-12-08)

- Optional `sampling_edit` for one conservative recipe shape.
- It permits one finite, canonical `--temp` value within 0-2, checks that the other
  argv and the artifact/guard identity are unchanged, and leaves undeclared or
  pinned recipes alone.
- Exact pinned recipes are untouched.
- Recorded evidence: independent Reviewer ACCEPT after the original output was
  recovered; 36 tests in 22.850s, OK, exit 0; repository check exit 0,
  failures [].
- The guard code was tested with synthetic missing model/head sizes. Synthetic file
  size evidence is not proof on an installed model, and no installed model load was
  performed.

The temperature adapter was the first accepted native UI capability. The typed
sampler UI recorded below is the current UI scope; this adapter's own acceptance
is unchanged.

## Accepted: official effort pure builder (2026-12-08)

- 23 tests, exit 0. Log:
  `artifacts/checks/2026-12-08_official_profile_revisions_verbose.txt`.
- Independent Reviewer verdict: ACCEPT.
- No write to the official engine and no native UI.

## Accepted: backend sampling validators (2026-12-08)

- Independently accepted validators for top-p, integral top-k and repeat penalty.
- 43 tests in 22.029s, `EXIT=0`.
- These are backend validators only: no installed declarations. This slice did
  not itself add a native UI; the typed sampler UI is a separate later slice and
  does not extend this acceptance.

## Accepted: controller typed DTO (2026-12-08)

- Typed DTO with multi-setting next-resolve/restore.
- Focused 43 tests, exit 0. Log:
  `artifacts/checks/mxe9j9oa-4-x7xk6i-profile-dto-top-k-tests.log`.
- Accepted.
- No installed declarations.

## Accepted: typed sampler UI (2026-12-08)

- Native typed controls for temperature, top-p, top-k and repeat penalty. A
  control is shown only when the controller declaration matches; there are no
  unknown or implicit controls, and top-k is an exact JSON integer (a float or
  boolean is refused, never rounded).
- Independently accepted in source. All four controls are undeployed: no
  installed opt-in, no deployment, no model load and no live validation.
- Full locked Cargo run:
  `cargo test --release --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml`
  passed 131 tests, exit 0, in 4.06s. Log:
  `artifacts/temp/engines-ui-working-set-full-cargo-test-20261208.log` (last
  lines: `test result: ok. 131 passed`, `exit=0`).
- This run predates later pending Restart edits. It does not cover them, and no
  Python or Restart result is claimed here.
- The earlier 125-test packaged milestone stands and is distinct: it was the
  release run behind the verified integrated offline package. The 131-test run
  is newer and source-only; it is not a package verification and does not
  replace the 125 milestone.

## Accepted: offline synthetic sampler fixture (2026-12-08)

Independent re-review accepted the offline synthetic sampler fixture after the
earlier revision exercise. Evidence:
`artifacts/checks/2026-12-08-sampler-profile-offline/` (fixture and verifier)
and `artifacts/checks/2026-12-08_sampler-profile-offline.log`
(`RESULT: PASS`, `EXIT=0`).

- The verifier ran from a different working directory outside the repository
  (the log records a `CWD:` under the user's temp directory), against the
  required repository layout.
- Profile SHA-256:
  `abc85b163177e6eac4a805709b809e5f8d5fc664c1c7ba3aa0ba3e4f42ff8d65`.
  Raw catalog SHA-256:
  `c06a021b9777aa904b68abeabddbc8715a8db7d083ad3df3aefb02f8fc06f25d`.
  Both are pinned by the catalog entries and by the editor document.
- Four declarations at version 1: `temperature`, `top-p`, `top-k`,
  `repeat-penalty`. Top-k is an exact JSON integer: the canonical token is
  `20`, and `20.5`, a boolean and the non-canonical `01` are refused, never
  rounded.
- Stale pins are refused: `Model catalog changed; reload before saving` and
  `Profile changed; reload before saving`, with no overlay written.
- Save, next-effective resolve and revert are exercised synthetically: the
  reverted effective profile is byte-for-byte the baseline bytes with SHA
  `abc85b163177e6eac4a805709b809e5f8d5fc664c1c7ba3aa0ba3e4f42ff8d65`, and a
  second revert restores the same exact bytes.
- The real bundled `validate_sampling_edit` runs. Only two artifact checks are
  substituted for the revision exercise: the plan resolver
  (`runtime_plan -> synthetic fixture plan`) and the file check
  (`verify_artifact -> no filesystem access`). The true plan refuses the
  placeholder executable (`Unreviewed guarded executable`) instead of
  weakening the guard.
- No install, model or GPU work: no installed/model file access
  (`0 denied of 202 file events`), no process spawn or network event, the
  fixture is never resident, and no real opt-in exists (the no-opt-in control
  is refused). The baseline source and deploy catalog are unchanged after the
  run, and scratch was cleaned up
  (`removed_files=5 removed_bytes=6165 exists=False`).

## Accepted: controller loaded-boolean correction (offline working source, 2026-12-08)

Independently accepted offline working-source correction in the model
controller. No old bundle was repinned, and there was no deployment, no model
load and no real UI.

- The loaded state is an exact boolean, not a truthy stand-in. An unknown loaded
  value is refused before publish, stop or load.
- When loaded is `false`, the next resolve reprepares the exact pinned revision
  only for a changed same-model revision, at the next explicit load or
  preparation - not on any GET/resolve or auto-load.
- When loaded is `true`, the live backend is preserved.
- A valid current revision with corrupt older history refuses.
- Full working `model_controller` SHA-256:
  `4e1ec47e152856e8344de951b3433c1b63838dac5b5b5980c2ef6b836f4724e6`.
  Editable SHA-256:
  `a623c53b1e202640dc562d6def533e1670196860242f6b5997744092d43594fc`.
- Receipts:
  `artifacts/checks/2026-12-08_profile-editor-loaded-bool-original.log`,
  `artifacts/checks/2026-12-08_profile-editor-loaded-bool-corrected.log` and
  `artifacts/checks/2026-12-08_profile-editor-loaded-bool-repository-check.log`.
- The targeted baseline ran 48 tests with failures=14 and errors=2, confined to
  two new tests, exit 1 per the original log. The corrected working source
  passed 48 tests in 13.575s, `OK`, exit 0, and the static check exited 0.
- The prior three original defects and the revision/history traces are retained.

This is offline working-source acceptance only: it is not deployment, not live
validation, not a model load and not a real UI, and it does not replace any
installed bundle.

## Official engine field survey (installed 0.1.75.2)

What the installed official engine control exposes. Line references are to the
installed Python sources.

| Location | Observation |
| --- | --- |
| `serve/runconfig.py:19-46,87-124,177-185` | The field schema excludes the required context, KV, MTP, effort and vision fields; the writer writes in place with a backup. |
| `profiles.py:135-150` | Structural validation only. |
| `setup.py:9862-9877` | The generated launcher binds one exact versioned config. |
| `server.py:9980-9981` | The engine reads its config on the next start. |

Managed-profile API finding:

- `source_config` is only a path.
- `if_source_sha256` is transactional, not a durable pin.
- Rollback restores the profile document, not the config bytes.
- Use the revision store if a future guarded launch is approved.

Interpretation:

- The installed in-place writer with a `.bak` backup is not the immutable revision
  contract above.
- Changing the startup file is not an authorized editor shortcut; the launcher
  binds one exact versioned config.
- These lines describe **configuration publishing and reading**. They are not live
  proof that the memory guards or admission checks hold at load time; that needs a
  load under the guard code.
- No installed write was made and none is authorized.

## Requested fields

The accepted native UI is the typed sampler described above, in source and
undeployed. Backend validators are not field acceptance.

| Requested field | Status |
| --- | --- |
| Context length | Unresolved |
| KV cache type | Unresolved |
| GPU layers / expert placement | Unresolved |
| CPU threads | Unresolved |
| Batch / ubatch | Unresolved |
| MTP / draft depth | Unresolved |
| Flash attention | Unresolved |
| mmap / resident | Unresolved |
| Vision projector | Unresolved |
| Sampling defaults other than temperature (top-p, top-k, penalties) | Typed native UI accepted in source for top-p, top-k and repeat penalty; undeployed, no installed declaration or live acceptance. Offline synthetic save/next/revert fixture passed (`EXIT=0`) |
| Thinking / effort | Unresolved |
| Official-engine fields (`--max-ctx`, `--kv`, MTP mode, effort, vision) | Unresolved |

Pinned profiles are unaffected.

## Live-owner dependencies

Live acceptance depends on the owner, and none of it is established here:

- An authorised idle boundary. Dated PIDs/listeners and refused browser
  connections are not current idle evidence, and no current idle is inferred.
- Authority to deploy or restart the controller, and the official engine's
  owner-visible opt-in.
- An installed opt-in so the accepted source is actually in the installed
  package.
- A real model load, plus an app save, load and byte-for-byte (SHA-256) revert.
  The offline synthetic fixture above does not satisfy this.

Do not start the controller without authority.

## Current status

- No deployment and no live validation.
- The typed sampler UI (temperature, top-p, top-k, repeat penalty) is accepted
  in source only; all four controls are undeployed.
- No installed declarations.
- The offline synthetic sampler fixture passed independent re-review
  (`RESULT: PASS`, `EXIT=0`); it is not an installed opt-in, a model load or
  live acceptance.
- Card acceptance still requires an app save, load and byte-for-byte (SHA-256)
  revert proof.
- Qwen4 official-engine app: the current app shares the fail-closed peer and does
  not unload it automatically (current status, 2026-12-08).

## Not claimed

- No deployment or live claim.
- No official-engine write.
- No deployed or installed sampler UI; all four typed controls remain
  undeployed.
- No installed declarations.
- No installed or live acceptance of top-p, top-k, repeat penalty or any other
  field: source acceptance is not deployment. The offline sampler fixture is
  synthetic and nonlaunchable, not an acceptance on an installed model.
- No installed or live acceptance from the offline fixture: it performed no
  install, model load or GPU work.
- No full card acceptance.
- No Python or Restart result is claimed; the full locked Cargo run predates
  the pending Restart edits.
- No command was rerun for this page. This update edited only this page; the
  earlier 2026-12-08 update also edited `docs/CURRENT-WORK.md`.

# Stopped-endpoint inventory and exact launcher binding (2026-12-08)

Record of the source change that keeps configured official-engine models visible
while the endpoint is not serving, and that separates a positively refused
endpoint from an occupied or unknown one. Documentation only; no model was
loaded and no service was started for this record.

## Status summary

Current status lives in the final sections: the offline acceptance evidence and
the read-only installed pair check at the end of this document. Everything above
them is retained history. In particular, the 29-test result belongs to the prior
source revision, and the earlier in-progress or failure statements were later
superseded; none of them describes the current state.

## Root cause

1. **The live model list was the sole inventory.** When the official endpoint
   was stopped, nothing was listed, so every model whose configuration was still
   installed on disk disappeared from the app.
2. **An unverified endpoint could read as "stopped".** A listener that answered
   with an error, an auth rejection or a malformed body was treated like a
   closed port. That is not an observation the socket made: only a real
   connection refusal proves that nothing is listening.
3. **Launcher authority was not proven.** A configuration could be offered as
   startable without confirming that the one generated launcher actually bound
   it. A loose or substring match would let a similarly named configuration, a
   commented line or a second `--config` inherit launch authority it never had.

## Source change

`scripts/runtime/interfence-engine/src/official.rs`:

- **Configured inventory is independent of the endpoint.** `inventory()` always
  discovers installed configurations from the official engine's own schema
  (`candidate-*\control\strata-*.json`: the exact `q4_lite` executable component
  and port, a non-empty model name, and a `--model` argument) and carries them
  in every probe outcome. Discovery reads files only; it starts no process.
  `installed_from()` orders rows newest candidate first, prefers the entry the
  launcher can actually start, and keeps one row per model name.
- **Live statuses prevail.** `models()` emits live entries first and skips an
  installed entry with the same model name. `start_blocker()` allows a start
  when the live engine already serves the requested model, and refuses a second
  engine when it serves a different one.
- **Endpoint states are observations, not guesses.** `probe_at()` returns
  `Live`, `Refused`, `Occupied` or `Unknown`. Only a real connection-refused
  observation yields `Refused` (the Windows loopback listener check exists
  because `connect_timeout` maps a refusal to `TimedOut`). An HTTP error status,
  an unreadable body, or a listener that accepted the connection is `Occupied`.
  No answer and no socket information is `Unknown`. `state()` reports `stopped`
  only for `Refused`; `start_blocker()` refuses on `occupied`/`unknown` and
  shows the reason; `start()` launches only after `Refused`, and re-probes
  immediately before the spawn so a late listener refuses instead of racing.
- **One exact launcher binding, no broadened authority.** `launcher_config()`
  reads the newest generated batch launcher in `candidate-*\control` (resolved
  at runtime, never hard-coded), ignores comment lines, tokenizes quoted values,
  and accepts exactly one `--config <path>` whose value is not another option.
  Zero, duplicate, flag-valued or unbalanced input is an error rather than a
  guess. An entry is startable only when that single binding resolves to its
  exact configuration path (canonicalized, case-insensitive comparison);
  otherwise it stays visible but unavailable with the reason.
  `verify_launch_target()` re-reads the same launcher and configuration paths
  before the spawn and refuses if either changed.

Supporting files: `src/model.rs` presents installed rows with `installed`,
`startable`, `launcher`, `config` and `unavailable`, while live rows carry
`live`; `src/main.rs` builds the snapshot from the merged inventory;
`src/ui.rs` shows the endpoint state and the start blocker.

## Evidence

Worker-run checks, exact commands:

- `cargo check --release --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml`
  -> exit 0. Log:
  `artifacts/temp/cargo-check-official-20261208-012601.log`.
- `cargo test --release --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml`
  -> exit 0, `29 passed; 0 failed; 0 ignored`. Log:
  `artifacts/temp/cargo-test-official-20261208-012614.log`.
- `delivery_check`: ok, on source only.

Focused tests covering this change:
`down_inventory_keeps_installed_rows_visible_and_live_empty_is_not_loaded`,
`probe_separates_refused_from_occupied_auth_malformed_and_live_empty`,
`installed_discovery_reads_only_the_official_engine_schema_and_dedupes`, and
`launcher_binding_is_exact_not_a_substring`.

The check log contains PowerShell `NativeCommandError` noise because cargo
writes progress to stderr; the log ends with `Finished release profile`, and the
recorded exit status is 0.

## Not claimed

- Independent review and an isolated build-only pass are underway, not complete.
- No native screenshot, no live start of the engine, and no deployment or
  activation is claimed by this record.
- No final repository check was rerun for this record; the logged checks above
  are the worker's results, not a rerun.
- No source or other documentation was edited by this record.

## Review qualification (2026-12-08, appended)

A reviewer found three current blockers in the change described above. They are
recorded here as findings; this record does not fix them:

1. `--config` token accepted on echo/non-launch line.
2. Controller unload before eligibility check.
3. Final config revalidation omits exe/port/model arg.

The evidence above is qualified, not retracted:

- The 29-test result (and the check result) belongs to the prior source
  revision, not to the current working tree.
- The test log contains the PowerShell wrapper's stderr message for cargo's
  progress line (`NativeCommandError`); it is wrapper noise, not a test
  failure.
- The exit statuses (0) were reported by the worker. They are not encoded in
  the log files.

The isolated build-only result is now verified for the previous source: it
compiled in release in 2m14s, but the isolated `build.ps1` exited 1 because
cargo 1.100.1 places the icon at a nested location that the old glob does not
match. The tracked package binary is unchanged (hash `52C929E2…B46342F8`). The
isolated tree was removed, freeing 441,601,978 bytes across 1,321 files. There
was no live start and no deployment. Evidence:
`artifacts/checks/2026-12-08_mxe9j1el_build-only.log`.

## Versioned package evidence (2026-12-08, appended)

The stale in-progress status is replaced by this later, versioned result. The
earlier `build.ps1` exit 1 record and its date above are kept as failure
history, not retracted.

- Isolated release build on the 34-test source plus the pre-bootstrap-order
  package revision: exit 0, 7 files, executable `1083d52d…a059d`, nested icon
  found, no real binaries modified, and 449,769,417 bytes of isolated outputs
  removed. Evidence:
  `artifacts/checks/2026-12-08_mxe9j1el-final_build-only.log`.
- Packager: the final reviewed source was accepted (optional bootstrap guard,
  8 checks exit 0; the root-guard 10 and resolver 15 results belong to
  preceding revisions).
- Final app peer lifecycle refusal: still being corrected.

This record claims no approved final app or package, no live start, and no
native screenshots. No command was rerun for this update.

## Final offline acceptance evidence (2026-12-08, appended)

This later, versioned evidence supersedes the earlier failure and in-progress
records above. They are preserved as superseded history, not deleted.

- Final offline reviewer-approved test run: 36 release tests,
  `EXIT_STATUS=0`. Evidence:
  `artifacts/temp/cargo-test-official-20261208-024421.log`.
- Source behaviour: shares the fail-closed peer; there is no automatic unload.
- Final package built on the reviewed code with the final build script:
  `CHILD_EXIT_STATUS=0`, release build 2m30s, SHA
  `E79D22D33A07E2F3CC8F44471BC18AA3678313789BFC915F0B04D28DA5E9C4EA`.
- Repository check: exit 0, `305/20/23`, no failures.
- Offline `delivery_check`: ok.
- Existing binaries were unchanged; 449,907,102 bytes of scratch were disposed.
- Accepted evidence logs:
  `artifacts/checks/2026-12-08_mxe9j1el-accepted_build-only.log` and
  `artifacts/checks/2026-12-08_mxe9j1el-accepted_repository-check.log`.

Unresolved by this record: native screenshot/click proof and live proof. No
other edits or commands were made for this update.

## Read-only installed pair check (2026-12-08, appended)

Read-only inspection of the installed `candidate-0.1.75.2` known pair. By source
walkthrough the pair matches the parser: model `qwen4-35b-a3b-compact`,
component `strata-q4-lite`, port 8083, context 131072.

- Python path checks: exit 0.
- BOM-free ASCII checks: exit 0.
- All exact pair files are non-reparse under the owned root.
- The Python executable lives in `candidate-0.1.52`.

This is not a claim about the whole inventory, a running app, a screenshot or an
authorized load. No command was run and no other mutation was made for this
update.

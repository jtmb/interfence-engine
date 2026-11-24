# Opt-in pre-prepare request pressure boundary - 2026-11-11

> Follow-up: [launch admission and native-state owner checks](2026-11-11-request-launch-native-state.md)
> cover deferred idle recovery, cancellation races and bounded native CPU memory/
> sampler owners. Request execution is still a simulated adapter; MTP carryover,
> actual post-submit abort and whole-model acceptance remain unqualified.

## Outcome and qualification boundary

An isolated native-server change now adds an **opt-in pressure gate before batch
preparation**. While blocked, active HTTP requests remain owned, batch/model work
is not submitted by that gate, and the normal queue can process cancellation and
metrics. A compiled native queue/response-reader plus authenticated loopback HTTP
fixture passes pressure, recovery, exact-owner cancellation and stale-cancel tests.

The fixture uses an **explicitly simulated model adapter**. It does not execute
the actual `server_slot`/`llama_context` state transitions or prove real-model
preservation. The real server-context source compiles, but its gate has not been
executed with a loaded model. Production is unchanged and the feature is not
selected. This is **not completed HTTP/model/ejection qualification**.

Post-submission allocation failures and native abort2 handling remain unsafe/
unqualified. Strict memory isolation from the preceding native rotation pair
still fails. Material live-model savings and sustained correct inference without
ejections remain unproven; no user-only decision or manual step blocks engineering.

## Why not retry every -2

Native `llama_context::decode` can complete earlier microbatches before a later
`process_ubatch` returns allocation failure. Its current cleanup removes positions
of the failed microbatch, not an established rollback of all recurrent/cache/
sampler/draft/request state. Therefore a return code alone does not prove a
side-effect-free, transient refusal.

The original inspected server path still maps negative compute status to an error,
clears processing prompt state and throws; native abort2 remains TODO. The new
change deliberately **does not relabel that path as safe**, reduce emergencies,
blindly retry the same decode, or install an in-flight backend abort callback.
`post-submit-source-refusal.json` retains this source gate as false.

## Actual source change

`server_request_pressure.hpp` supplies a small model-agnostic policy and read-only
Windows host observer. The environment selector
`STRATA_NATIVE_REQUEST_PRESSURE=1` is explicit and off by default; it is not added
to any installed profile, launcher or controller descriptor.

The native `server_context::update_slots()` calls the gate **before** its existing
batch preparation, TTS/realtime processing and decode loop. For active work:

1. Require both RAM availability and commit headroom>=2GiB.
2. Once blocked, require an additional256MiB recovery margin. Idle boundaries do
   not forget that hysteresis.
3. Invalid host telemetry stays blocked instead of becoming zero pressure.
4. Synchronize target/draft contexts, then wait on the existing queue condition
   variable for at most50ms; a new task or shutdown wakes it sooner.
5. Requeue a normal continuation and return **without preparing a batch**.

The gate itself neither clears prompts, releases slots, samples, processes tokens
nor changes cache/context/precision/MTP/placement. Queue wait is bounded and does
not consume or reorder tasks. Cancellation still runs through the normal matching
task-ID branch, now synchronized before release when the feature is enabled.
It does not release other request owners or attach short-lived callback userdata
to asynchronous inference.

The Windows observer uses actual available physical RAM and commit pages from
`GetPerformanceInfo`, with validity and multiplication-overflow checks. The
non-Windows implementation returns unavailable, not invented healthy readings.
Its source compiles; the fixture injects observations rather than exhausting RAM
or commitment. These scheduling thresholds do not change the200MB emergency
guards, reserve settings or other safety policies.

This gate covers the **active-request pre-prepare boundary only**. Request launch/
cache loading, pressure arriving between native microbatches, actual post-submit
abort/failure rollback and whole hybrid/recurrent/MTP integration still need their
own ownership/atomicity contracts. Do not activate a sparse whole-model route on
this component test alone or claim all HTTP pressure paths now preserve state.

## Native queue/HTTP evidence

The CPU-only executable links the existing `server-context` component library,
including the actual server queue and `server_response_reader`. A loopback-only,
ephemeral HTTP fixture supplies an explicitly simulated model adapter; it uses
neither controller8082/private19082 nor a model/inference server. Test-only HTTP
authentication is separate from private credentials.

Observed native result:

```json
{
  "state": "passed_CPU_native_queue_HTTP_with_simulated_model",
  "native_server_queue": true,
  "native_response_reader_stop": true,
  "HTTP_loopback": true,
  "RAM_commit_unknown_and_hysteresis_waits": true,
  "committed_state_preserved_while_blocked": true,
  "cancel_only_exact_owner": true,
  "stale_cancel_does_not_release_reused_slot": true,
  "submissions_after_recovery": 2,
  "duplicate_submissions": 0,
  "remaining_active_owners": 0,
  "real_model_loaded": false,
  "post_submission_abort_recovery_qualified": false
}
```

Two requests remain unsubmitted while host pressure is injected. The HTTP metrics
request succeeds during that wait; unauthenticated metrics are refused. Stopping
one HTTP reader invokes the native reader's cancellation path and releases only
its simulated owner. Reusing that slot gets a new native task ID; a stale cancel
for its former owner cannot release the replacement or peer. RAM, commit, unknown
telemetry and hysteresis cases preserve the peer's committed fixture state. Only
healthy recovery submits each surviving request once. This is a component/transport
test, **not natural model output or loaded-server acceptance**.

The exact owned test process exits0 and positively retires. Process module
inspection sees no Vulkan DLLs, and its HTTP listeners are gone before exit. No
weights, engine initialization, provider/goal plugin startup or production route
is involved.

## Build failures and evidence

Private root: `D:\Codex\strata\model-setup\2026-11-11-request-pressure-v1`.

- The first pure header hook refused two `terminate()` matches before any native
  edit. `declaration-v2.json` pins the unique server-queue anchor correction.
- Build1 preserves Windows/Winsock include-order failure. Build2 fixes the include
  order and retains idle pressure hysteresis, then refuses ambiguous brace-initialized
  HTTP headers. Build3 uses typed headers but refuses an omitted split-HTTP-library
  link. All failed logs/source/receipts remain.
- Build4 links the existing `vendor::cpp-httplib` target; no HTTP stack replacement,
  dependency download or SDK/global policy change. Current boundary manifest is
  **`build-receipt-v4.json`**. Reusable native server/mtmd components are kept for
  subsequent integration, not copied into production.
- `native-CPU-HTTP-result.json` /`native-CPU-HTTP.stderr.log`: exact test outcome,
  module/listener and retirement evidence.
- `post-submit-source-refusal.json`: destructive compute status path stays visible
  and unqualified, rather than being hidden by passing pre-prepare tests.

The existing inference runtime remains described by the preceding
`2026-11-11-sparse-backing-v1/build-receipt.json`; no inference DLL was installed or
replaced in this stage. Native server source changes and CPU-built components are
not deployed/serving activation.
That old manifest's **root CMake source pin no longer describes current source**:
this stage adds only CPU server/HTTP build targets there. The exact original
matches `before-CMakeLists.txt`; the boundary manifest pins the new file. The
closeout helper's overbroad unchanged-source assertion and its explicit single-
path reconciliation are preserved in `source-pin-closeout-refusal.json`. Do not
rewrite the older manifest or claim its entire source map still matches.

Next qualify request-launch admission, structured pre-submit backend refusal with
observed no-side-effect provenance, and actual cache/recurrent/MTP/sampler/lease
ownership across abort or partial processing. Retain fail-closed handling of unknown
native outcomes until that contract is proven. Only then attempt whole-model
integration, guarded live savings and sustained correct inference.

## Final verification

366 CPU tests pass, with one deliberate ownership skip (367 scheduled).
Repository checks pass184 Python syntax files /20 skills /22 PowerShell files.
All214 protected hashes and25 deployed modules match; inference DLLs and earlier
native inference source are unchanged except the explicitly reconciled root
CMake target extension. Actual boundary source matches the declared transforms.

The CPU HTTP Job positively retired and its exact PID is absent. Final native
controller inspection is idle/unloaded with no private listener; replaced goal
ID/objective/status/budget and original model-failure report remain unchanged.
Two empty owned scratch directories were removed; reusable native server/mtmd
builds, unique failures and receipts remain. `final-verification.json` explicitly
keeps loaded HTTP, post-submit abort/failure, whole-model/live-savings/sustained-
inference qualification false. No model load, service restart, production feature
selection, commit, push, publication or CI occurred.

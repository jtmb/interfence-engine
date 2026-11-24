# Managed build interruption / admission recovery — 2026-11-08

The screenshot's `Previous managed Qwen admission requires operator review`
was a persistent controller latch, not a compiler or handoff error. CyberTiel's
preceding managed run stopped with `Stale/future telemetry`. Its preserved report
confirmed exact process, action-worker and telemetry-worker retirement; observed
events/native logs contained no hardware/native error. The recorded PID was
absent and private model ports were free. The controller then rejected later
requests because the retired marker remained at the family-wide admission path.

## Repair

- Event polling first reads only the latest record. An unchanged cursor no longer
  causes 64 old event records to be rendered every 250 ms. New-event backlog,
  cursor reset and hardware-error checks remain intact.
- Event reads precede PDH memory collection; timestamps describe the actual
  counter readings rather than time preceding the event query. The one-second
  freshness limit/watchdog was not relaxed and stale counters are not relabelled.
- A known timing stop may archive its admission only after matching process
  identity, positive process/worker retirement and clean observed event/native
  evidence. Unknown telemetry, hardware errors and retirement uncertainty remain
  fenced. This allows a later request to establish fresh telemetry; it does not
  automatically restart, resume goals or replay a build.
- Failed admission reports `stopped`, not an indefinite `starting` state.

The owner-selected 200 MB physical-RAM cutoff, other resource checks, model,
context, quantization, caches, profile and catalog bytes remain unchanged.

## Activation and evidence

Only the idle, unloaded owned controller was restarted. The twelve-file source
descriptor now selects `D:\Codex\strata\runtime\telemetry-timing-2026-11-08`, with
only the two guard modules changed from the previous deployment. Previous source
and exact descriptor-before bytes remain available for rollback at a stopped
boundary. The deployment helper accepts a new simple runtime version-directory
name and still refuses an existing destination or unrelated source changes.

The original marker was archived byte-for-byte as
`admission-reviewed-timing.json` in its original
`2026-11-08_195344_886591_managed-cybertiel-UD-Q4_K_XL` run directory, alongside an
explicit operator-review receipt. The original result/logs were not rewritten.

Verification:

- 82 focused guard/managed tests passed with the controller running; the existing
  nested-Job test passed with it stopped. The changed failed-admission status was
  checked separately. All owned fixtures were reconciled/removed; exact paths and
  bytes are in `runtime/telemetry-timing-2026-11-08-checks.json` and the check output.
- Twelve real Windows sensor reads passed the unchanged freshness limit;
  maximum measured collection time was approximately 15 ms with no new errors.
- Repository check passed (84 Python, 22 PowerShell scripts, documentation,
  provenance and skills), without model work.
- One authorized functional controller request returned exactly
  `CONTROLLER_READY`, HTTP 200, natural stop: 206 prompt / 21 completion tokens.
  The selected CyberTiel was loaded/ready afterward, zero requests in flight,
  no guard reason, and an observed 200,000,000-byte RAM cutoff. Source hashes and
  running-controller source ownership were verified. Receipt:
  `runtime/telemetry-timing-2026-11-08/functional-recovery.json`.

The model was left available for the owner's explicit retry, subject to the
existing idle policy; no interrupted user session/build was automatically resumed.
This short request does not prove long-build stability or a performance result.
No Monitor-browser acceptance, model/profile change or benchmark is claimed.

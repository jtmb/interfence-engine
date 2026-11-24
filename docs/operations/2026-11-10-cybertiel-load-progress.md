# CyberTiel load repair and native loading overlay — 2026-11-10

> **Subsequent correction:** the short ready observation below was later followed
> by an unrelated`vgc` service failure and retry lockout. See the
> [subsequent recovery repair](2026-11-10-cybertiel-retry-recovery.md); this earlier
> point-in-time pass is not sustained stability or the final current deployment.

## Delivered

CyberTiel loads again. The native **Memory guards** controls and model-loading
overlay are built, installed and visually inspected. One changed **load-only**
check reached ready at about25 seconds and stayed ready for15.203 seconds afterward.
No generation or benchmark request was sent. The model was left loaded for the
owner, and a subsequent connected MCP snapshot confirmed CyberTiel loaded/idle,
without an error. Do not reload this passing check merely for reassurance.

The earlier C: build-space blocker is resolved: before building, admission found
31.14GiB free on C: and349.89GiB on D:, above the15/18GiB build requirements.
The existing D:-scoped toolchain ran release/locked/offline with two compile jobs;
no dependency download or unrelated disk cleanup was needed.

## Actual failure and narrow repair

The preserved failed attempt reached native readiness in20.188 seconds, then was
stopped for `new WHEA/display/System error`. Its sole event was record193682:
provider **Volsnap**, event25, level2. Windows describes C: shadow copies being
deleted because their storage could not grow in time. This was not a WHEA/display
failure, and the already-repaired200MB RAM/commit settings were active.

Only this exact event shape (including a positive integer record ID) is now a
nonfatal **interactive** warning. It remains in the guard report, bounded to64
distinct warnings with an explicit truncation flag. WHEA, driver, unknown/malformed
System errors, telemetry failures and all resource/ownership/retirement checks
remain fatal. Benchmark/private9B screens keep their separate rules.

All87 original telemetry samples replay successfully under this narrow exception;
every other guard passes. Review required matching process ownership, positive
engine/action/telemetry retirement, unchanged report hash, no native/telemetry
errors, no live matching process or model listener, and only reviewed event evidence.
The exact CyberTiel admission was archived byte-for-byte beside its report as
`admission-reviewed-volsnap25.json`; no unknown fence was cleared. The separate
`qwen-managed-admission.json` and original failed report remain unchanged.

Original report SHA256:
`bc88934c17b2394f32f64703a0f53ccc87fef703e61e7926eaecf71298e7350c`.
Reviewed marker SHA256:
`85f3f34f5e189e222753042667d15185bef3a2977ebd1897cc51fd22a67f0734`.
Review never automatically reloads a model.

## Native overlay and visible limits

The overlay appears for app-requested and externally observed controller loads.
It blocks conflicting model controls and shows model identity, native milestone
and elapsed time. The load-only observation recorded:

`preflight → telemetry → starting → vision → weights → context → vision → ready`.

Progress remains unknown while loading: the animated bar is **indeterminate**,
not a percentage guessed from elapsed time, log dots, allocations or model size.
Only successful native health sets readiness/100%; the overlay disappears afterward.
Post-load guard stops remain visible in controller status and the app rather than
being hidden behind a successful load response.

**Memory guards** exposes ten persistent interactive settings, explicit decimal
MB units, unsaved/saved state and the limits captured by the last load. The four
physical RAM/commit admission/stop defaults are **200,000,000 bytes (200 MB)**.
Scroll below the fields for **Save memory guards**, **Reload saved values**,
**Restore 200 MB defaults**, and captured effective limits. Saving uses the
authenticated controller API and applies only on the **next load**; it never
restarts or interrupts a resident model. No hidden8/5GiB interactive commit
reserve remains. See the [settings contract](2026-11-10-configurable-interactive-guards.md).

## Activation and preservation

The owned controller was idle/unloaded before activation. Its final17-file source
deployment is:
`D:\Codex\strata\runtime\cybertiel-load-progress-final-2026-11-10`.
Five existing runtime modules changed relative to the prior interactive-settings
deployment: guard, managed guard, routing, controller and settings documentation.
The dedicated review utility is an explicit operator action, not an automatic
startup hook. Prior source directories/descriptors remain available for rollback
only at an owned safe boundary.

Installed native app SHA256:
`d6150b226a2d4efbe178ac5416b9b6d9d2705f8ab8ce317f556ce62faf81d449`.
Preserved previous executable SHA256:
`646515a004e2960749086ef5f4533cac9f2b14311de86d726980051c24b2d6a9`.
The app was opened with `--no-startup-load --memory-guards`, without changing its
saved startup preferences. Catalog/public default, seven advertised profiles,
saved guard values, credentials, original model assets and unrelated workloads
were preserved. No precision/context/cache, CPU placement/thread, driver or
pagefile change was made.

## Checks and evidence

- **13 Rust tests passed**, including overlay visibility/no-fabricated-percentage,
  guards-page units/draft preservation, metadata/startup and layout checks.
- **188 CPU tests passed, one deliberate ownership skip (189 scheduled)**. The
  native harmless-child ownership fixture was skipped to preserve the live
  controller mutex; it is not reported as passed.
- Repository validation passed **108 Python files,20 skills,22 PowerShell files**.
- Actual native screenshots were captured and inspected: loading overlay,
  visible200MB controls, and ready state with overlay removed.
- The functional check confirms unchanged inference-request count and zero sent
  inference requests, native-health readiness and15.203s stable-ready observation.

Private receipts, rollback executable and screenshots:
`D:\Codex\strata\model-setup\2026-11-10-cybertiel-load-progress-v1`.
Key files: `installed-app.json`, `functional-check.json`,
`final-cpu-verification.json`, `final-cpu-tests.log`, `repository-check.log`,
`loading-overlay-native.png`, `memory-guards-native.png`,
`cybertiel-ready-native.png`, and `interfence-engine.before.exe`.

This proves this changed load and native progress display, not long-running
stability, generation correctness, occupied128K behavior, Monitor-browser/native
OpenCode acceptance or a speed upgrade. Ornith's generation-time correctness
cause and quality-preserving120TPS remedy remain unverified; its protected inputs,
failures and research hold are unchanged. No commits, pushes or publication.

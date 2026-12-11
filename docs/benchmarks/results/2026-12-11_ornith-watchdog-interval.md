# Attribution limits of the retained Ornith telemetry

`mxjipeqq-j3-davbki`, read-only follow-up to `fc93ad2`. The report
predates NVIDIA stage labels. Its `unknown` field cannot distinguish
an event query, PDH call, scheduling delay or another failure.

## Provenance (Toronto, 2026-12-11)

- The process listening on the controller port started at 13:08:04
  using the packaged control-0.1.77 Python and the checkout's
  `scripts/runtime/model_controller.py` entry point. An entry-point
  path is not a hash of the running Python modules.
- The managed session began at 13:08:16. The preserved result file's
  last-write timestamp is 14:21:42. The device telemetry source write
  was 14:41:37; commit `2bc0111` followed at 14:44:39.
- The selected-adapter path in `guarded_qwen_backend.py` supplies
  `device_telemetry.GuardedTelemetry`. Comparing `2d44905` and `2bc0111`
  shows that the older adapter did not set `stage`. The guard in
  `2a33bee` used `getattr(..., "stage", "unknown")` on timeout.
  The newer labels cannot retrospectively locate the stall.

## Last observed interval

The history is explicitly truncated to 4096 samples. The retained
monotonic timestamps span 1040.250 seconds. Of 4095 successive
differences rounded to milliseconds, the median was 250 and nearest-rank
p99 was 266. The last difference, 516 ms, was the maximum and the
only one at least 500 ms. The last sample recorded 1608 MiB available
RAM and 11843 MiB commit headroom (floored to MiB).

The adapter timestamps after reading system events and before PDH
collection. The guard waits for a queued sample, not a difference
between two recorded timestamps. The final 516 ms gap therefore neither
measures the missing interval nor contradicts the one-second timeout.
The 4398.297 seconds between baseline and final sample and 4406.346
seconds between plan and result file writes are different clocks and
boundaries. Their difference is not the stall duration.

The report and marker SHA-256 values still match `fc93ad2`. There is
no new evidence qualifying the stop for the existing retry policy.
Preserve the marker and retirement record. A future authorized recovery
would need a supported review decision and confirmation that the
diagnostic adapter is actually loaded. No restart or retry was attempted.

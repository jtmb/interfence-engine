# Owner-selected interactive physical-RAM cutoff — 2026-11-08

The owner explicitly selected **200 MB = 200,000,000 bytes** and rejected the
assistant-chosen 4/5 GiB interactive physical-RAM limits. Those old limits are not
an owner requirement. The managed interactive guard now admits/keeps a model at
or above 200 MB available physical RAM, and stops below it. Both foreground and
telemetry-worker checks receive the same cutoff; there is no hidden 5 GiB RAM
override on the selected managed CyberTiel profile.

This is a narrowly scoped physical-RAM policy change, not a performance result.
Benchmark physical admission/floors remain unchanged. Commit headroom, GPU
reserve/shared-growth, paging, errors, telemetry validity, suspended ownership,
queueing and exact retirement remain separate checks and can still reject/stop
a request. Model weights, context, caches, sampling, selected profile and catalog
bytes are unchanged. No model was loaded and no low-memory stress test was run.

## Activation and recovery

The controller was confirmed unloaded with zero requests in flight; Ubuntu had
only the coordinator active and Kali had no active sessions. The existing owned
Windows launcher stopped/restarted only that controller. Its hash-verified source
descriptor now selects `D:\Codex\strata\runtime\interactive-ram-200mb-2026-11-08`.
Only `guarded_qwen_backend.py` and `qwen36_allocation_guard.py` changed among the
twelve deployed modules. The old deployment remains intact. Exact descriptor
before bytes, source hashes, deployment and activation receipts are in the new
directory. Restore that descriptor only at an owned stopped boundary for rollback.

`deploy_interactive_ram_policy.py` defaults to a no-load check; `--apply` requires
the controller stopped and refuses unknown source changes/existing destinations.
The running controller's command line and every selected source hash were checked
after activation; authenticated status confirmed selected CyberTiel, unloaded,
zero in-flight requests and no model processes. Monitor-browser acceptance is not
claimed. The existing C: launcher remains a compatibility bridge: Windows refused
the unsigned UNC PowerShell launcher, and no execution policy was bypassed.

## Verification and failure evidence

79 focused guard/managed checks passed initially. One benign Windows nested-Job
check correctly refused the occupied controller mutex; that exact check passed
with the owned controller stopped. All 80 applicable checks therefore passed at
their appropriate boundary, without a model/GPU load. New cases exercise 1 GiB
availability, the exact 200 MB boundary, below-threshold retirement, unchanged
benchmark defaults and independent commit/GPU checks. All created guard fixtures
were reconciled and removed by their existing containment/retirement checks.

The reported handoff source `ses_e427622d3ffeK7sXR0xcaqiKSE` successfully transferred
to `ses_e4257344effeerlNI0UhngIfCC`. Its successor worked for about 16 minutes before
the controller's physical-RAM stop. The preserved abort sample reports 4.68079 GiB;
samples less than one second earlier include 9.62 GiB, with the sampled model
working set approximately unchanged. The owner's 10 GB observation is compatible
with those samples. The source of the abrupt system-wide allocation is unknown;
post-unload recovery was not established as its explanation. All original stop
receipts and session histories remain untouched.

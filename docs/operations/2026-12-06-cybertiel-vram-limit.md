# CyberTiel keeps GPU weight placement fixed

**Decision, 2026-12-06: live GPU weight release and refill are unsupported by
the current profile and controller.** Do not describe the GPU request-admission
policy as adaptive weight placement. This is a software capability limit, not
proof that the driver never pages GPU memory or that another engine could not
implement migration.

The controller reports `live_gpu_layer_resize: false`. It samples adapter-wide
dedicated and shared GPU memory, which does not identify the model's pages. The
policy can make new requests wait for measured headroom and can adjust the
request-admission target within configured bounds. It does not move weights,
resize the context, change placement, or modify active requests. The separate
RAM working-set adapter does not change this GPU limit.

The November 14 live record saw 30 flat samples on one process:
18,413,928,448 dedicated bytes and 1,084,235,776 shared bytes. December 6 P1
reported peaks of 20,138,029,056 dedicated and 3,502,727,168 shared bytes.
Neither observation identifies a released weight page or a verified refill
on the same process. No GPU-pressure experiment or live migration was run
for this decision.

This decision changes no profile, protected binary, guard, driver, BIOS, power,
or pagefile setting. A future recovery claim needs a reviewed migration
mechanism and same-process evidence linking verified release and refill to
the model's GPU weights, with correct inference afterwards and existing guards
intact.

Evidence: [November 14 live record](2026-11-14-adaptive-ram-live.md) and
[December 6 sustained attempt](2026-12-06-sustained-70tps-attempt.md);
controller contract in `scripts/runtime/residency_policy.py`.

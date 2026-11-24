# Residency recovery accounting — 2026-11-10

## Outcome and boundary

The controller's recovery policy incorrectly counted RAM reclaimed from its own
model as spare capacity. Corrected source accounts for the model's observed refill
demand and refuses relaxation during low/unknown commit headroom or paging pressure.
**250 CPU checks pass, with one ownership skip (251 scheduled).** The correction
is installed at a verified idle/unloaded boundary. This is not sustained-inference
acceptance or a solution to private-commit exhaustion.

## Latest preserved failure

The later real run stopped at **131,563,520 bytes available RAM**, below the
unchanged 200,000,000-byte emergency cutoff. The report contains 3,240 samples,
491 verified physical-residency adjustments, and confirmed backend/action/telemetry
retirement. Its final verified maximum was already the configured **1 GiB minimum**.
The report's SHA256 remains:
`8ea49cfa3cec4111da2a9c9ff1799543fe35a2a66fd6830576f1d1601f862a4f`.

The prior [physical-residency report](2026-11-10-proactive-physical-residency.md)
describes earlier failures and installation, not this later run. All originals
remain intact. Fixing earlier unsafe restores does not establish that the final
stop at the minimum could have been prevented.

## Corrected policy

`scripts/runtime/physical_residency.py` remains a metadata-selected, model-agnostic
adapter. No model name, inventory size or family decides its budget.

Before restoring unrestricted OS limits, it now requires:

```text
available RAM >= target + hysteresis + max(0, observed demand - current working set)
```

The demand reference is the largest working set observed in that owned process's
current lifetime. It is not a complete future footprint estimate. If restoring
that observed demand is unaffordable, only the existing bounded recovery path can
increase the cap: at most 128 MiB per second with measured spare headroom.
Both unrestricted restoration and bounded increases are blocked when commit is
unknown, below the saved stop threshold plus hysteresis, or paging reads and
writes signal pressure. Low physical RAM may still tighten the cap. Every verified
limit change resets the settling interval; ownership/native readback remain required.

Snapshots expose the demand reference, required restore headroom, minimum commit
headroom for recovery and deferred reason. No saved setting/schema/profile rewrite
is needed. The 200 MB RAM/commit emergencies, minimum maximum-budget, GPU placement,
precision, context, KV, MTP, sampling and other workloads are unchanged.

## Frozen replay, not an invented successful run

The append-only `incident-policy-comparison.json` runs the installed old source and
corrected source on the **same unchanged recorded observations**. It instantiates
only pure policy objects, not Windows actuators, a model, inference or a benchmark.
Original emergency checks run before actuator decisions, as in production.

| Open-loop requests | Old installed policy | Corrected source |
| --- | ---: | ---: |
| Bound maximum | 483 | 477 |
| Restore OS limits | 8 | 5 |
| Final maximum | 1 GiB | 1 GiB |

The old replay reproduces all 491 recorded adjustments. At **four old restore
samples**, observed free RAM was insufficient for the corrected full-refill test.
For example, at 854.578 seconds the old policy restored with 4,526,751,744 bytes
free and a 1,073,647,616-byte working set. The observed demand reference was
9,930,829,824 bytes; full restoration required **11,204,665,856 bytes**, not 4.53 GB.
The corrected policy keeps a bound at that observation.

Different policies can restore at different instants. Four insufficient-headroom
observations are not a claim of four fewer total restores. After decisions diverge,
the saved working sets are not observations of the corrected runtime. No resource
reading is changed, no freed RAM is simulated, and hypothetical successful readback
only updates policy bookkeeping. The final RAM failure is reproduced exactly at
sample 3,239 / 863.516 seconds under the unchanged emergency check. **No prevention,
latency improvement or sustained-inference pass is inferred from this replay.**

## CPU evidence and native allocation audit

- Focused suite: 31 passes, including refill accounting, commit/paging inhibition,
  settling reset and the synthetic Windows cap/data-integrity/restore check.
- Full current runtime suite: 250 passes, one deliberate ownership-mutex skip.
  The separate historical 28 frozen-declaration refusals remain unchanged.
- Repository check: 120 Python syntax files, 20 skills and 22 PowerShell files pass.
- Synthetic child in the full suite: 106,831,872 to 33,492,992 bytes working set
  with a verified 32 MiB maximum, unchanged mapped/private hashes and original
  limits restored. This tests the mechanism, not model stability.

The read-only native audit finds grow-only Vulkan scratch (`prealloc_x`,
`prealloc_y`, `prealloc_split_k`, partials) and context/device sync-staging buffers.
Their exact retained allocation sizes and Windows commitment contribution are not
measured. `ggml_vk_cleanup` is **not a safe live-trim API**: it also destroys
fences, descriptor pools and command pools. Any future trim needs serialized GPU
completion, cache/reference invalidation, exact byte accounting and independent
numerical/state-preservation checks. A working-set cap cannot reclaim commitment.

The pinned backend already has an opt-in `GGML_VK_MEMORY_LOGGER`; it was not
enabled or changed here, and this frozen log contains zero allocation-logger
events. Source review shows that it records requested sizes (rendered rounded),
not exact Vulkan allocation requirements or Windows commitment; its device/host
split tests only `DeviceLocal`, which may coexist with `HostVisible`. It therefore
cannot by itself quantify reclaimable private commitment. The saved log has69
buffer-geometry entries and the process peak was19,505,799,168 bytes private, but
printed geometry totals are not a live allocation/commit census.

`native-allocation-measurement-plan.json` records the next required accounting:
exact allocation/requirements bytes, memory-type/heap flags, ownership/imports,
persistent versus rebuildable categories, paired lifetimes and measured process
commit before/after a serialized safe point. The existing backend synchronize
wrapper completes work and graph-cleans, but is not itself a live trim and does
not prove shared device staging can be released across contexts. No new logging
flag, native patch, DLL build or test inference was activated for this audit.

The existing projector is 902,822,016 bytes / 334 tensors; its largest stored
tensor is 42,467,328 bytes. `clip.cpp` reads one tensor at a time into a temporary
vector, not another full-projector copy. Vector capacity/reallocation peaks are
unmeasured. The Vulkan 1 GiB suballocation limit is a grouping/max-buffer limit,
not proof of a 1 GiB reservation for every small tensor. Historical ReBAR controls
do not demonstrate a private-commit fix. Native source/assets are unchanged.

## Ownership and remaining work

The new 25-file deployment is
`D:\Codex\strata\runtime\recovery-accounting-2026-11-10`. Only
`physical_residency.py` changed. At 03:01 UTC November 11 (November 10 Toronto),
authenticated status showed no resident model, transition, request or benchmark;
the failed backend and workers were positively retired and the private port had
no listener. The exact recorded controller was stopped and served unloaded using
the owned launcher. The original descriptor/deployment remain retained. All185
other protected paths and saved guard bytes/revision are unchanged; all25 installed
module hashes match source. There was no app/native DLL change, model load,
inference, benchmark, goal action or reassurance retry. Unloaded activation proves
installation, not real-work stability or new live adaptation.

The original project successor's objective was replaced in another client; its
newer goal remains separate. A fresh read now reports that replacement paused
after a timeout. No goal is restored/resumed/cleared and no completed project
write is replayed. Current active clients discovered at preflight use remote
providers, not the local controller. Activation rechecked native idle/unloaded
status and exact controller identity immediately beforehand; loaded or busy would
have meant defer, not interrupt.

Receipts and reproducible replay script:
`D:\Codex\strata\model-setup\2026-11-10-recovery-accounting-v1`.
The existing 186 protected hashes, prior deployments, unique failures and native
assets remain protected. No reassurance load, inference, benchmark, goal resume,
download, pagefile/driver/thread tuning, commit, push, publication or CI is implied.
Sustained real-work acceptance and private-commit reclamation remain open.

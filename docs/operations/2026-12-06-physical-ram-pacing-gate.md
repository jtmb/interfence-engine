# Physical-RAM pacing gate: bounded CPU proof and reviewed decision - 2026-12-06

Status: **qualified offline, decided NOT to deploy, live criterion NOT
exercised**. The bounded CPU/source proof passes; the acceptance criterion
**"one declared live load under measured pressure" was NOT exercised**. Saved
guards, the installed admission-only bundle and the protected projector are
unchanged. This document never implies the gate was live-proven.

## What the gate is

`ggml_vk_admit_host_commit` in
`native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp` already checks
Windows commit before each native Vulkan allocation. The physical-RAM option
adds a second check against `MEMORYSTATUSEX.ullAvailPhys`:

- `STRATA_VK_HOST_COMMIT_ADMISSION` = `1;<floor>;<margin>;<max_wait_ms>`.
- `STRATA_VK_HOST_RAM_ADMISSION` = the same shape; it refuses to run without the
  commit policy.
- Each policy returns `proceed`, `wait` or `expired`. A non-proceed decision
  sleeps 20 ms and retries until the saved wait budget expires, then throws
  before the allocation.

It is **not a saved guard setting**. The floor it would use is the saved
`ram_stop_bytes` (200,000,000), with the margin/wait from the interactive policy
(`native_allocation_runtime.policy_record`). Deployment would require the
`vulkan-admission-mtp-host-ram-v1` adapter, a manifest carrying the host-RAM
gate receipts, and `host_ram_admission: true` in a profile descriptor. The
installed bundle is the admission-only `b8dc8bc3...`; no host-RAM bundle or
profile is installed.

## Is the decision made before allocation?

Yes, by source inspection:

1. `ggml_vk_create_buffer` creates only a `VkBuffer` handle
   (`createBuffer`) and asks for its memory requirements. A `VkBuffer` carries
   no memory until `vkAllocateMemory` and `vkBindBufferMemory`.
2. `ggml_vk_admit_host_commit(mem_req.size)` runs before either
   `allocateMemory` call (import path and normal path).
3. The returned lock is held for the rest of `ggml_vk_create_buffer`, so the
   check and the allocation are serialized in-process. A refusal destroys the
   handle and throws `OutOfHostMemoryError`.

A CPU probe that never allocates can therefore observe the exact decision the
loader would make for a given free-RAM reading.

## Evidence

### Focused fixture

Files: `scripts/checks/verify_physical_ram_pacing.py` (driver),
`scripts/checks/host_ram_pacing_real_probe.cpp` (real telemetry),
`scripts/checks/host_resource_admission_probe.cpp` (existing synthetic probe).

The driver extracts the gate function **verbatim** from the native source
(line 15 through its closing brace), writes it as the fixture header, compiles
with MSVC 14.44 and runs:

- **12 synthetic cases**: disabled, legacy-physical-low,
  legacy-commit-recovery, both-boundary, ram-recovery, both-recovery,
  ram-expired, commit-expired, ram-without-commit, invalid-ram,
  telemetry-failure, overflow-refusal.
- **5 real-telemetry cases** against the actual Windows reading (no synthetic
  wrapper, no allocation, no GPU, no model). Each case re-samples free RAM
  immediately before it:
  - `real-disabled`: no override, admitted immediately (elapsed 0 ms); the
    synthetic `disabled` case separately proves zero telemetry queries.
  - `real-proceed-production-floor`: 200 MB floor + 200 MB margin, admitted
    (observed cushion at least 18 GiB).
  - `real-proceed-nonzero-floor`: 1 GiB floor + 1 GiB margin, admitted (observed
    cushion at least 16 GiB).
  - `real-would-pace`: floor = **total physical RAM + 1 GiB**, 150 ms budget;
    refused after 157-180 ms with
    `Host RAM allocation admission wait expired before native allocation`.
  - `real-would-pace-zero-wait`: same floor, zero budget; refused immediately.

The driver also asserts, programmatically, that the gate call (line 164) is
before both `vkAllocateMemory` calls (lines 218 and 235), and pins
`host-commit-admission.hpp` to SHA-256
`a6983837c98db419ed56334931673e7b2f526da6e030883a2bc3692c9bdcecc5`. A
`test_physical_ram_pacing.py` wrapper enforces those source pins inside the
normal unit suite.

**Correction - the first 17/17 was non-deterministic.** The first fixture
version derived both "would pace" floors from one free-RAM sample taken near
the start of the run. Free RAM drifts by 1-2 GB within a run; an independent run
observed it rise about 1.2-1.5 GB, the charge became obtainable, and the gate
legitimately admitted. The gate behaviour was correct; the test expectation was
not. The fixture now re-samples per case, and the "would pace" floor is total
physical RAM + 1 GiB: `ullAvailPhys` can never exceed `ullTotalPhys`, so no
drift can admit that charge. The earlier `17/17` log remains on disk as the
non-deterministic record; it is superseded by the three consecutive runs below.

The extracted function's SHA-256 is
`c6221c8faeced074e7a6811399f1104207cc292a4b30ca94eaf45b9c8058063d`, identical to
the pin in the 2026-12-06 CPU log. The function text is the whole generated
header, so this is an exact source-identity check, not a resemblance.

Command and result (three consecutive runs, all exit 0):

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B scripts/checks/verify_physical_ram_pacing.py
```

Each run: `{"checked": 17, "passed": 17, "failed": 0}`. Full raw output of all
three runs is in `artifacts/checks/2026-12-06-physical-ram-pacing-cpu-r2.log`
(UTF-8). The fixture refuses to overwrite an existing evidence log.

What this proves: the decision is a pure function of the real available-physical
value and the policy, evaluated before allocation. What it does **not** prove:
wait-then-recovery on real telemetry (recovery is covered only by the synthetic
cases, because no memory hog or controlled pressure was allowed), that a real
loader reaches the gate with the real per-allocation charge, or that a load
survives real pressure. The exact available/floor boundary regime - floor above
available but below total physical RAM, the realistic pacing case - is covered
only by synthetic telemetry, because creating it on real telemetry would
require controlled pressure, which this card forbids and the owner has not
approved: the synthetic `both-boundary`, `ram-recovery` and `ram-expired` cases
cover it, while the real-telemetry cases prove wait-and-expiry and refusal of
an unsatisfiable floor.

### Repository checks

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B -m unittest discover -s scripts/checks -p 'test_*.py'
python -B scripts/checks/check_repository.py
```

- Unit suite: exit 0, **688 tests, OK (skipped=33)** in 297.8 s. Log:
  `artifacts/checks/2026-12-06-unittest-full-r2.log` (UTF-8).
- Repository check: exit 0, **300 Python files, 20 skills, 23 PowerShell
  scripts, no failures**. Log:
  `artifacts/checks/2026-12-06-check-repository-r2.log` (UTF-8).

The new wrapper adds exactly one test (`Ran 1 test` alone); the remaining
difference from the earlier 686 is concurrent work in the shared checkout.

Rust: this delivery made no Rust change - the gate is native C++ and the UI
already renders the physical-RAM adaptation status. The checkout's `guards.rs`
is nevertheless modified, so here is the raw git evidence rather than a bare
"untouched" claim:

```text
$ git diff --stat -- scripts/runtime/interfence-engine/src/guards.rs
 scripts/runtime/interfence-engine/src/guards.rs | 190 ++++++++++++++++++------
 1 file changed, 145 insertions(+), 45 deletions(-)
$ git status --porcelain -- scripts/runtime/interfence-engine/src/guards.rs
 M scripts/runtime/interfence-engine/src/guards.rs
```

That working-tree modification is not part of this delivery: the paths this
delivery changed are the two probes and driver, the suite wrapper, and this
document.

## Reviewed decision: do not deploy now; keep default-off

Reasons:

1. **The live-load criterion is unexercised.** A live CyberTiel load DID run
   on 2026-12-06 under the owner's "load and qualify now" authorisation
   (`docs/operations/2026-12-06-cybertiel-frozen-8k-live-control.md:18-21`), and
   the gate was not active during it; pressure never occurred (minimum 8.21 GiB
   available RAM and 15.49 GiB commit headroom against 200 MB floors), and no
   authority exists for a gate-ENABLED load under controlled pressure
   (`docs/operations/2026-12-06-cybertiel-pressure-observation.md:25-32`). A
   synthetic or real-value decision proof cannot show that the gate makes
   CyberTiel load under pressure.
2. **The load path is unproven.** The probe proves the decision, not that the
   loader reaches it with the real allocation charge, nor that waiting helps
   instead of just delaying a load that would still be refused.
3. **No qualified deployment exists.** The host-RAM adapter requires a manifest
   with native default/enabled, refusal and shader receipts plus a profile
   descriptor. Only the admission-only bundle is installed; deploying would be
   an unqualified change.
4. **The existing working-set adapter already addresses physical residency**
   after load. The gate only paces before allocation; an unmeasured change to
   load behavior is not justified by a CPU proof.
5. **Nothing here needs a switch to be useful.** Keeping it default-off costs
   nothing and preserves every current guard.

## Rollback

This delivery deployed nothing, so the rollback is: **no action** - verify the
pins below. The gate is not a saved setting and
`D:\Codex\strata\runtime\interactive-guard-settings.json` must never be edited to
enable or revert it.

If a future deployment happens, restore the exact before-image in the profile
that carried it (the deployment receipt must name that file):

- `native_allocation.adapter`: `vulkan-host-commit-admission-v1`
- `native_allocation.manifest`:
  `D:\Codex\strata\native-allocation\mtp-cold-boundary-v1\runtime-bundle.json`
- `native_allocation.manifest_sha256`:
  `b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9`
- remove `host_ram_admission` (or set it `false`) and ensure
  `STRATA_VK_HOST_RAM_ADMISSION` is absent from the launch environment.

Revert by editing that profile at an owned idle boundary and retiring only the
owned backend through the controller. Verify with:

```powershell
python -c "import json,hashlib,pathlib; p=pathlib.Path(r'<profile>'); d=json.loads(p.read_text()); n=d['native_allocation']; assert n['adapter']=='vulkan-host-commit-admission-v1' and n['manifest_sha256']=='b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9'; print('restored')"
```

## Unexercised acceptance criterion

Exact wording recorded as not met:

> **"one declared live load under measured pressure"** - NOT exercised.

What would be needed: owner authority for one declared **gate-enabled** live
load at an owned idle boundary (controller unloaded, empty queue, no other
backend, official Qwen4 stack retired), a qualified host-RAM native bundle
staged with a reviewed rollback, and a measured pressure source that is not a
deliberate memory hog - natural pressure inside the declared window, or a
separately approved frozen reversible memory envelope; controlled pressure has
no explicit owner approval
(`docs/operations/2026-12-06-cybertiel-pressure-observation.md:25-32`). The
2026-12-06 live loads do not count: the gate was not active and pressure never
occurred. The load would need frozen requests, independent correctness,
guard/ownership/retirement evidence and the same unchanged pins recorded here.

## Saved state after this work

Log: `artifacts/checks/2026-12-06-physical-ram-pacing-guard-pins-r2.log` (UTF-8).

- Saved guard values: `ram_admission_bytes`, `ram_stop_bytes`,
  `commit_admission_bytes`, `commit_stop_bytes` all **200,000,000**.
- Settings SHA-256:
  `9f5ab0ccffa8cf4fdabd9304da51e246bccefe2ea46ce3e79f18083c0ae19ddb`.
- Installed admission-only bundle manifest SHA-256:
  `b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9`.
- Protected projector (`...\mtp-cold-boundary-v1\runtime\mtmd.dll`) SHA-256:
  `1985d8781626c37cde641f2a3921076dce55688b6147199ede3e57147fa9a37c`.

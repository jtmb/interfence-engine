# CyberTiel host-RAM comparison: recovered inputs, no live run

The frozen request and correctness checker are recoverable. The historical
control and candidate profile bytes match their installed catalog pins, but
their shared H-drive bundle is not available in the checked D-drive roots.
Do not repoint the old profiles to the interactive admission-only bundle:
the original receipt expected five changed libraries and 1,575 original
shaders verified in order. The current bundle changes only the Vulkan
library and does not contain the cold-boundary fix.

## Code-path finding: no separate host-RAM bundle is required

The missing input is only a historical receipt, not missing native code. The
candidate profile names adapter `vulkan-admission-mtp-host-ram-v1` and
manifest `H:\AgentArtifacts\projects\veyra\tests\2026-11-14-cybertiel-adaptive\native-commit-v1\host-ram-integration-v1\runtime-manifest.json`,
pinned at `1997c54bdd18425fa30fac37d6b9a1a9a723e8f7f98b8207f601d463c00aacf4`
(`deploy/profiles/cybertiel-host-ram-v1-candidate.json` lines 92-94; the control
profile carries the same three fields). No copy survives: the H: parent chain
stops at `H:\AgentArtifacts\projects\veyra\tests` (the dated directory is
absent), a bounded depth-8 search of `H:\AgentArtifacts` found no host-ram name,
a bounded depth-6 search of `D:\Codex\strata` found only the two profile JSONs,
and `deploy/` holds no preserved manifest JSON. The hash now exists only as a
reference in those profiles and this document.

The host-RAM admission is the same code path as commit admission, selected at
runtime, not a separate compile:

- `native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp:15` defines
  `ggml_vk_admit_host_commit`; `:17` parses `STRATA_VK_HOST_COMMIT_ADMISSION`
  and `:18` parses `STRATA_VK_HOST_RAM_ADMISSION`; `:20-22` refuse RAM
  admission without commit admission; `:164` is the single allocation gate.
- The policy lives in `ggml/src/ggml-vulkan/host-commit-admission.hpp`.

The installed admission-only bundle already contains that code. The
`mtp-cold-boundary-v1` manifest (`runtime-bundle.json`, SHA-256
`b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9`) pins its
`ggml-vulkan.dll` at
`e2544679e778277ec2fe0530909445548b64db5b659729d3ad80dca009813f91`
(42,001,920 bytes). `D:\Codex\strata\native-allocation\build-receipts\vulkan-build-receipt.json`
records that exact DLL hash and the two source files it was compiled from:
`ggml-vulkan-buffers.cpp` at
`6149d52690cf3a9038845ef840f594f403069a6ab1d64ff4d243a3d2df8d186f` and
`host-commit-admission.hpp` at
`a6983837c98db419ed56334931673e7b2f526da6e030883a2bc3692c9bdcecc5`. Both
preserved files under `native/llama.cpp` hash to exactly those values, so the
installed DLL was built from the very source bytes that carry the RAM policy.
A binary string search of the installed DLL finds `STRATA_VK_HOST_RAM_ADMISSION`,
`STRATA_VK_HOST_COMMIT_ADMISSION`,
`host_ram_admission: waiting allocation_bytes`,
`host_commit_admission: waiting allocation_bytes`,
`Host RAM admission requires host commit admission` and
`Host RAM allocation admission wait expired before native allocation`.

Determination: **no separate host-RAM bundle is required and none was built.**
The earlier "cannot be produced" premise is closed as unnecessary, not as
impossible. The host-RAM component changes only `ggml-vulkan.dll`; the other
four members of the historical composite adapter came from separate treatments
(projector mapping, sampler-backup elision, OpenMP wait). Two limits remain:
the `vulkan-admission-mtp-host-ram-v1` descriptor also demands those four
changed members and its manifest gate fields, so it cannot validate against the
installed admission-only bundle unchanged - enabling host-RAM through the
installed bundle needs a new reviewed descriptor, and
`native_allocation_runtime.py` currently sets `STRATA_VK_HOST_RAM_ADMISSION`
only for that composite adapter (closed 2026-12-06: the installed-bundle
declaration `vulkan-host-ram-admission-v1` is now honoured - see below). Live
qualification would still require an authorised model load with both admission
variables set, observed RAM refusal and resume, and the standard benchmark
evidence; none of that ran here.

| Recovered input | SHA-256 |
|---|---|
| Frozen 8K request, sorted-key JSON with original model ID | `983cc3d43ecb852d19505ce15665eeed98619df10dd1571661e4333d3eb5804b` |
| Exact frozen prompt text | `f3286d42023b536b820c3434e3e893f835b610d6ffdf16f30fd8717364333350` |
| Independent interval checker source | `9fc3c5e04e2ae56328eda4fb2c2b392ec88ba8ef18098d55506602ef904eab27` |
| Preserved expert placement source (not an arm difference) | `2ccde37e650427d96d8670b5d7b47bb3d110f12ff2bf286cec2421eee41bab87` |
| Missing historical native bundle manifest | `1997c54bdd18425fa30fac37d6b9a1a9a723e8f7f98b8207f601d463c00aacf4` |

The request uses the 186-record intervals fixture. The independent
`scripts/benchmarks/verifiers/verify_intervals_v2.py` checks actual code
against 600 seeded cases and a large-endpoint case. The runner also checks
exact ordered context keys, a natural stop, at least 512 output tokens,
positive draft activity, exact native/client counts and no reused prefix.
The previous run hit the 8,192-token cap without code; it is not a valid
comparison position.

The read-only selector test ran `selected_requests(..., fresh_8k=True)` and
`frozen_reference_matches` against the retained request archive. It exited 0:
position 1, 8,538 templated prompt tokens, 8,192 total output cap, evidence
in `artifacts/checks/2026-12-06-host-ram-frozen-request.log`.

`scripts/benchmarks/cybertiel_host_ram_preflight.py` now provides an offline
declaration. It verifies the two profile hashes, requires that the only arm
difference is the physical RAM selector, checks the common native bundle
through the existing validator, and checks the frozen request and independent
verifier hashes. It emits B/A/A/B with four distinct receipt names and has no
launch option. Five focused tests passed with a synthetic bundle; the real
historical H-drive pair was refused before reading its manifest or launching
anything. This is not evidence that a rebuilt D-drive bundle passes.

## Proposed replacement, not authorized to run

The freshly rebuilt cold-boundary Vulkan library already contains the
default-off physical-RAM selector; the current installed admission-only
library contains it too, but its adapter does not enable it. Do not rebuild
just to add the selector, or relabel the two-library rebuild as the historical
five-library adapter. A replacement comparison needs a new versioned
validator and an owned D-drive manifest. It must pin both changed libraries
and every unchanged member against the preserved baseline. It must not claim
complete shader order on the strength of duplicate byte matches.

The read-only probe matched both Vulkan DLL fingerprints and found the
physical RAM switch and its refusal message in both. It did not set the
switch or observe a paused load. See
`artifacts/checks/2026-12-06-host-ram-static-selector.log`.
All four saved RAM and commit admission and stop values read back as
200,000,000 bytes. The installed manifest, settings and protected projector
fingerprints are in `artifacts/checks/2026-12-06-cybertiel-readonly-guard-pins.log`.

Before any full-model run, require four owned native fixture positions:
selector off and on, each with a complete 262,144-byte transfer comparison;
then separate RAM and commit refusals with the corresponding native messages.
These fixtures still use the GPU and need separate authority. The existing
commit-only verification cannot qualify the RAM selector.

After the server restart, a read-only check found no shared-controller,
official-engine, or private-backend listeners and no model engine process.
The owner authorized the four synthetic GPU checks **only at verified idle**;
that approval does not include a model load, benchmark, install, change to
saved guards, or promotion. The idle and GPU identity checks must be repeated
at the point of execution.

On the recorded 2026-12-06 run after the marker fix, verified idle was
**unreachable**: the shared controller was listening on port 8082 (PID 9704,
the live `strata` provider) and the preflight refused verbatim with
`Protected port 8082 is active`. A transient CyberTiel backend also listened
on 19082 earlier in the same session and was gone at the recorded run;
nothing was stopped by this work. The controller genuinely owns the GPU and
that refusal is correct. The four owner-authorised synthetic allocation
checks were therefore **not executed**; they require an owner-authorised
controller stop, which is outside this session's authority. No receipt was
created and no position ran.

At a later verified idle boundary (PID 9704 gone, no protected-port
listener, the preserved Qwen admission record not live), the fixed preflight
returned `{"idle_preflight": "passed"}` and the owner-authorised four-position
fixture was executed once. It **failed at position 1** and stopped:
`default` spawned and was retired with native exit `3221225781`
(`0xC0000135`, STATUS_DLL_NOT_FOUND); `ram-enabled`, `ram-refuse` and
`commit-refuse` were not sent. No GPU allocation, tensor transfer or model
load occurred. The durable one-shot receipt records `failed_spent` with
probe SHA-256 `4bc7e5f65e12a3143fdb3f1ac02e8bc42262f984849f6cde6d766187943242d9`
and is preserved at
`artifacts/checks/host-ram-candidate-f3af25cd45c13cf3417587375f01da0b76e398ce290adf14945612f6062daa10.jsonl`;
it was not replayed or deleted.

Read-only diagnosis of the cause: `ggml-base.dll` statically imports
`libomp.dll`, which is absent from `System32` and was not copied beside
`probe.exe` (only `ggml.dll` and `ggml-base.dll` were). The other imports
(`MSVCP140.dll`, `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`, `vulkan-1.dll`)
resolve from `System32`. The pinned `libomp.dll`
(`a12116ba72d1d6820407cf30be23da04ce79d6bb8a71a5ee71759c5a1faa6f1c`) is now
staged beside the probe.

After that staging fix, one authorised retry ran under a **new receipt
identity**:
`artifacts/checks/host-ram-candidate-f3af25cd…-retry-c9b3dc86edfa.jsonl`. A
retry is permitted only when the previous receipt is terminal and the harness
source differs from the one it recorded (`verify_host_ram_candidate.py`
`--retry`); the failed receipt stays preserved. A static import check of
`probe.exe`, `ggml.dll`, `ggml-base.dll` and `ggml-vulkan.dll` found every
dependency resolvable before the retry spent anything. At verified idle
(`{"idle_preflight": "passed"}`) all four positions passed, each retired with
exit 0:

| Position | Result |
|---|---|
| `default` | `{"model_loaded": false, "passed": true, "preserved_bytes": 262144}` |
| `ram-enabled` | `{"model_loaded": false, "passed": true, "preserved_bytes": 262144}` |
| `ram-refuse` | RAM refusal expected and observed: `{"expected_allocation_refusal": true, "model_loaded": false, "passed": true}` |
| `commit-refuse` | commit refusal expected and observed: `{"expected_allocation_refusal": true, "model_loaded": false, "passed": true}` |

The receipt ends `{"positions": 4, "state": "passed_synthetic_only"}`.
Saved guard revision `9f5ab0cc…` was unchanged before and after every
position, `gpu-hold.json` stayed inactive, no model was loaded and no listener
was left behind. This qualifies the bounded synthetic path only: it is not a
model-backed comparison and not a promotion.

The compiled one-shot verifier is `scripts/checks/verify_host_ram_candidate.py`
with `scripts/checks/host_ram_candidate_probe.cpp`. The default declaration
and compile-only check passed without initializing Vulkan. At execution
preflight, the idle check exited 1 on `qwen-managed-admission.json` before
the GPU identity query. A bounded read identified `stopped_requires_review`,
reason `dedicated GPU headroom early-stop limit`, `retired: true`, recorded
process pid 24724 (gone), fingerprint
`d8e55280e114a4c2febcfef2862106dc231f6be9802d5becb592c21af9fbe158`.

That refusal was a defect in the idle preflight, not a live admission:
`scripts/checks/verify_host_ram_candidate.py:244` refused on file existence
alone without reading the record. The fix reads each record and refuses only
while it is not positively retired or while its recorded PID still exists
with the recorded creation time; malformed, unreadable or oversized records
still refuse (fail closed), and a live matching process always refuses. The
focused suite `scripts/checks/test_host_ram_admission.py` proves both
directions (5 tests, exit 0). The record was neither moved nor deleted: it
still blocks if its process were alive. Evidence:
`artifacts/checks/2026-12-06-host-ram-idle-preflight-after-fix.log`.

The follow-up read-only review matched the report to the marker and found
the original process gone, both workers retired, and zero Windows, native,
or telemetry errors in the saved evidence. The runtime's resource-stop
predicate passed. That is not sufficient for normal recovery: the installed
handler only accepts a matching CyberTiel interactive load record, and this
record belongs to the separate Qwen guard. The marker and report were
re-read unchanged. Evidence:
`artifacts/checks/2026-12-06-prior-admission-readonly-review.log`. The
record is preserved unchanged; the liveness fix neither moves nor deletes it
and still refuses while its recorded process is alive.

Both arms must load the same pinned library bytes and differ only in the
physical-RAM selector. A leaves the variable absent; B sets it from the same
saved RAM settings. Both retain native commit admission.
Keep the protected projector, fixed CPU16 placement, weights and all experts,
131072 context, Q8 target and draft cache, integrated MTP, thinking,
sampling, and 8192 total output cap unchanged. Do not run the dynamic
expert placement fitter in either arm. The stricter benchmark guards must
be enforced in both arms in addition to saved interactive guards.
Neither current route enforces both: interactive mode injects the native
variables but does not apply the strict bounded benchmark policy; benchmark
mode refuses interactive overrides and does not inject these variables.
A reviewed comparison-only route must refuse on either policy without
editing saved settings or starting a second controller.
`scripts/runtime/host_ram_comparison_policy.py` composes the two existing
policies offline. Both inspect the same sample and time with independent
timers; either can refuse. Five synthetic tests cover stricter saved values,
strict-only refusal, timers, and invalid inputs. This helper is not wired
into a live route.

One possible new condition is a common server-side reasoning budget of 6,144
tokens, preserving thinking and the total cap while leaving room for code.
This would be a changed generation condition and must be reviewed and
verified as effective before running; it is not evidence that pacing
corrects truncation. Do not use it if reasoning must remain unbounded under
the original cap. Keep exact request bytes and record any private model alias
normalization separately.

Use the single controller and one owned backend, fresh for each position:
candidate/control/control/candidate. Verify retirement and unchanged pins in
between, and stop on an invalid position. Disclose all sent, unsent, and
failed positions with count, correctness, load, first-token latency,
prefill/decode rates, memory, and retirement. No speed claim or promotion
without two valid matched pairs and independent review.

## Harness identity

`artifacts/checks/2026-12-06-host-ram-harness-declaration.log` is the
one-shot verifier declaration (exit 0, no Vulkan initialization, no model).
The candidate tree under
`artifacts/checks/UNQUALIFIED-not-installed-sdk357-cold-ses_db4c98056ffeb5wPsV50e7Fpn0`
contains exactly 11 hash-pinned files plus its receipt; the receipt
`UNQUALIFIED-evidence.json` pins to
`f3af25cd45c13cf3417587375f01da0b76e398ce290adf14945612f6062daa10` and
every member was re-verified against it.

| Identity | SHA-256 |
|---|---|
| `scripts/checks/verify_host_ram_candidate.py` (retry declaration) | `c9b3dc86edfa0fd48bdf74fb90708b24bcf51049a302fa65ed8f37d6b6938c1c` |
| `scripts/checks/host_ram_candidate_probe.cpp` | `4a8aaa5c7cc1eb77b1fb9d510f61263da9c5c67e2d5431a3e3430c41b730ba83` |
| `scripts/checks/host_commit_native_probe.cpp` | `9d34da0dcd3db7538c87a04e94cbb7b14662f8de9fd7c62f9fa13c310a7865cf` |
| `ggml.lib` / `ggml-base.lib` | `ccefa197...b41d` / `768cf32f...bd29c` |
| `vulkan-1.lib` / `vulkan.h` | `02caa31b...52b3` / `2d1a6f00...1de` |
| `cl.exe` / `link.exe` | `7a154e51...a831` / `359b5861...62be` |
| Frozen 8K request (sorted-key JSON, original model ID) | `983cc3d43ecb852d19505ce15665eeed98619df10dd1571661e4333d3eb5804b` |
| Exact frozen prompt text | `f3286d42023b536b820c3434e3e893f835b610d6ffdf16f30fd8717364333350` |
| Independent interval oracle `verifiers/verify_intervals_v2.py` | `9fc3c5e04e2ae56328eda4fb2c2b392ec88ba8ef18098d55506602ef904eab27` |

The frozen request has 8,348 raw and 8,538 templated prompt tokens with an
8,192 maximum output. The retained request archive was not re-located in
this session, so those fingerprints are retained evidence
(`artifacts/checks/2026-12-06-host-ram-frozen-request.log`) and the pins in
`scripts/benchmarks/cybertiel_host_ram_preflight.py`, not re-derived now; a
future run must re-verify them from the archive before sending.

## Declared comparison design

B/A/A/B: candidate, control, control, candidate, one fresh owned backend per
position under the single controller. Both arms apply a common server-side
`--reasoning-budget 6144`: the installed b11988 runtime advertises it
(`--help`: "token budget for thinking: -1 for unrestricted, 0 for immediate
end"), and the repository already uses 4,096/6,144 budgets in the 9B screen.
It keeps the exact frozen request bytes, thinking, and the 8,192 total cap
while leaving at least 2,048 tokens for the answer. Each position must show
the budget was effective (bounded reasoning-token count from the response
usage or native log) and stop naturally; a cap hit, missing code, failed
oracle, fewer than 512 output tokens, no draft activity, a reused prefix, a
guard refusal, changed pins, or failed retirement invalidates the position
and stops the run. The 2026-12-06 position 1 hit the 8,192 cap without code
and is recorded invalid; it is never replayed unchanged. Two valid matched
pairs are required before a pooled/paired rate is reported, and no promotion
follows without the full gate and independent review.

The official Qwen4 engine was **loaded** at the read-only entry check; the
controller selected CyberTiel but did not have it loaded. The host-RAM
comparison is unrun. No running workload was stopped, and no model, guard,
or install file changed.

## Declared installed-bundle host-RAM descriptor (source only, NOT deployed)

The structural blocker above is removed as source work. The new descriptor
`deploy/declarations/cybertiel-host-ram-admission-installed-v1.json` (SHA-256
`6ba378e9164718ff0486c56ab5ef2a599799916a3f7059df6b8f2eb87fdb5e10`) declares
the distinct adapter `vulkan-host-ram-admission-v1` with this complete native
allocation descriptor. It lives outside `deploy/profiles/` on purpose: that
directory is the live deployment snapshot, and a source-only declaration there
would be reported as missing from the install.

| Field | Value |
|---|---|
| `adapter` | `vulkan-host-ram-admission-v1` |
| `manifest` | `D:\Codex\strata\native-allocation\mtp-cold-boundary-v1\runtime-bundle.json` |
| `manifest_sha256` | `b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9` |
| `host_ram_admission` | `true` |

It requires exactly one changed bundle member, `ggml-vulkan.dll` at
`e2544679e778277ec2fe0530909445548b64db5b659729d3ad80dca009813f91`, and pins
the installed manifest at `b8dc8bc3…`. It declares no sampler-backup elision,
OpenMP wait policy, buffer packing, explicit Vulkan memory policy or CPU
projector mapping because the installed bundle changes none of those members
and its manifest carries none of their gate sections. It also requires the
installed manifest's own `host_commit_admission` declaration
(`STRATA_VK_HOST_COMMIT_ADMISSION`, changed source
`ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp`, and a 64-hex CPU receipt), which
is present and pinned by the manifest hash.

At plan time it sets `STRATA_VK_HOST_COMMIT_ADMISSION` (as every native
allocation adapter does) and, only because `host_ram_admission` is explicitly
`true`, `STRATA_VK_HOST_RAM_ADMISSION`; both use
`1;<floor>;<margin>;<max_wait_ms>` from the saved guards
(`1;200000000;200000000;30000` with defaults).
`scripts/runtime/native_allocation_runtime.py` now selects the RAM variable for
either host-RAM adapter. The historical composite adapter keeps its exact descriptor fields,
five changed members and manifest gates. The installed manifest was not edited.

Dropped from the historical composite descriptor, and why each is genuinely
absent from the installed bundle:

- `llama.dll`, `llama-common.dll`, `llama-server-impl.dll` and `mtmd.dll` are
  byte-identical to the preserved baseline in the installed bundle; only
  `ggml-vulkan.dll` differs. Those four carried the projector mapping,
  sampler-backup elision, OpenMP wait and KV/memory-policy owner changes.
- The installed `runtime-bundle.json` has `host_commit_admission` only. It has
  no `host_ram_admission`, `sampler_backup_boundary`, `mtp_cold_boundary`,
  `cpu_projector_mapping`, `memory_policy`, `buffer_packing` or
  `kv_memory_priority` section, so the historical gates cannot be satisfied
  without inventing evidence.
- The historical pair still pins the gone H: manifest `1997c54b…`, remains
  byte-unchanged (`60c054d4…` candidate, `d54ac2fe…` control) and stays
  historical.

Declared, not enabled: no catalog entry, saved setting, default activation or
service action references the new descriptor. Absent declaration leaves behaviour
unchanged: the retained adaptive and fast profiles are byte-identical and
declare no native allocation, and the installed commit-only profile still sets
no RAM variable. The focused module
`scripts/checks/test_cybertiel_host_ram_admission.py` (7 tests) covers the
installed pins, refusal for another manifest pin or bundle member, environment
selection and the unchanged default paths.

Promotion caveat from review: the new adapter's manifest gate requires only
the `host_commit_admission` receipt
(`scripts/runtime/native_allocation_runtime.py:233-245`), while the historical
composite adapter required a full `host_ram_admission` gate section
(`:203-232`). The installed manifest has no RAM section, so **this artifact
must not be promoted without RAM-specific native evidence on the actual
installed bytes.**

Still required before any live use: an authorised model load with both
admission variables set, observed RAM refusal and resume, matched comparison
evidence and a reviewed decision to promote it. This descriptor is **NOT
deployed**; nothing was installed, and no model, GPU or service was touched.

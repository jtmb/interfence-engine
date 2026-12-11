# NVIDIA GTX 1660 Ti: Ornith implementation plan

Date: 2026-12-10 (America/Toronto)

Status: delivered and qualified; the owner's >=30 tok/s decode threshold is met by Ornith 1.0 9B Q4_K_M (42.8-44.7 tok/s). Inkling 2 Mini SQ-10 and Qwen4 Compact were measured below the threshold and removed from the deliverable on 2026-12-10.

Repository baseline: `99973fbc315334df80bb4b4acc368c28ff29ef25` on `main`

Baseline tree: `51f51a2652cd20d6853d48b65c0f8644b57b466b`

## Scope update (2026-12-10, owner decision)

This plan was written for three candidates: Qwen4 Compact, Inkling 2 Mini SQ-10
and Ornith 1.0 9B Q4_K_M. On the target machine the first two measured 2.3-6.3
and 12.9-14.9 decode tok/s, with the physical limits recorded in
[the qualification record](https://github.com/jtmb/interfence-engine/blob/main/docs/operations/2026-12-10-nvidia-1660ti-qualification.md).
The owner directed that only the model that works be kept, so MOD-01 and MOD-02
are **removed** from the declarations, profiles, launch integration and offered
model list. Their measurement history stays in the qualification record; no
result was deleted or rewritten. The delivered scope is MOD-03 alone.

## Goal and delivery boundary

Deliver the selected Ornith 1.0 9B Q4_K_M on the owner's father's computer, one model at a time, through a verified NVIDIA/CUDA route alongside the existing Vulkan/AMD routes. Reuse upstream engines and existing lifecycle controls; justify further optimization with measurements.

The owner requested a review of the repository as it stands and a PR containing the plan and handoff, then authorized the implementation and live qualification. The documentation PR is merged (`01e604c`); the implementation, tests and qualification record are committed on `main` (`2d44905`, handoff correction `0b94ab5`). No second ZIP, workbook or planning hierarchy was created; this repository remains the workflow. The plan's remaining "pending" language below is the historical planning state for the removed candidates and the deferred comparisons, not a claim that nothing was delivered.

The machine is **GTX 1660 Ti / 6 GB VRAM, Ryzen 5900X, 16 GB DDR4, SATA storage without NVMe**. Observed there: Windows 11 Pro build 10.0.26300, driver 610.88 / CUDA UMD 13.3, SATA SSD. The measured results are recorded in the qualification record above.

Read [the fresh-session handoff](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/HANDOFF.md), [the structured tracker](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/plan.json) and [the validation record](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/VALIDATION.md) with this plan. The tracker's WP-01 to WP-08 are done, and the removed-model scope change is recorded in DEC-07.

## 1. Selected artifact and initial operating envelope

| ID | Exact selection | Delivered Interfence route | Verified file |
| --- | --- | --- | --- |
| MOD-03 | `ornith-1.0-9b-Q4_K_M.gguf`, from `ornith-ai/Ornith-1.0-9B-GGUF` | The repository's guarded llama.cpp b13146 CUDA 12.4, all 33 layers on the GPU, `--load-mode none` | 5,629,108,704 bytes, SHA-256 `5720d1f6...`, revision `3296bc7a...` |

MOD-03 is a dense 9B model. Runtime packages and staging need additional disk space. The immutable revision, exact byte count and SHA-256 are resolved and stored in the declaration (`scripts/runtime/nvidia_models.py`).

The starting profile is text only, one active request and **4,096 total context tokens**, including prompt, reasoning and answer. Vision is excluded from qualification. Quantized q8 KV is explicit and measured.

**Owner viability threshold (2026-12-10):** the selected model must reach at least **30 decode tokens per second** on this machine to count as viable. It is a hard acceptance input for WP-07/WP-08, measured with the same 4K text-only profile, one model at a time. It may not be met by changing model, quantization, context, reasoning/output requirements or guard settings. Ornith measured 42.8-44.7 tok/s and meets it.

There is no fixed GPU-layer count or promised token rate in the abstract; the measured result is 42.8-44.7 tok/s with all layers on the card. The file alone consumes much of the card's capacity; KV, compute buffers and display use must also fit.

### Removed candidates (kept as history)

| ID | Selection | Measured decode | Why it was removed |
| --- | --- | --- | --- |
| MOD-01 | `Qwen4-35B-A3B-Compact.strata` **and required** `Qwen4-35B-A3B-PLE-Q4.gguf`, from `strata-engine/Qwen4-35B-A3B-Strata` | 2.3-6.3; the 3K-token prompt was reset after 205 s | 23.01 GB active state on a 16 GiB host: 39.9 % of experts and the 10.7 GiB PLE table stream from SATA. A 32 GB host is the documented minimum. |
| MOD-02 | `Inkling-2-Mini-SQ-10.strata`, from `strata-engine/Inkling-2-Mini-Strata` | 12.9-14.9; clean bench ceiling 13.8 | Engine 0.1.73 pins only 1.38 GiB of experts in VRAM; the setup-default SSD path never produced a token on this SATA machine. |

The owner removed both on 2026-12-10. Their artifacts remain under `artifacts/nvidia-1660ti/`; the downloaded weights were not deleted.

## 2. What the current repository establishes

| Finding at the pinned baseline | Consequence for implementation | Source |
| --- | --- | --- |
| Vendored llama.cpp already has `ggml-cuda` and SM75 support. It detects GTX 16 devices without Tensor Cores and describes an alternative MMQ build. | Start with existing CUDA support; no new kernel is justified yet. Preserve the custom patch inventory. | SRC-04, SRC-18 |
| `backend_updates.release_plan()` selects Windows Vulkan llama.cpp assets and HIP-RDNA3 Strata assets. `backends.rs` has corresponding labels. | Add explicit backend-variant metadata and compatible CUDA artifacts; keep existing IDs, defaults, side-by-side manifests and rollback. | SRC-02 |
| `NativeTelemetry` creates `_AmdWindows(0)` and requires the exact RX 7900 XT identity. Preflight and several runtime plans pin `Vulkan0`. | NVIDIA needs an identity-checked guard adapter. Bypassing the guarded route is not equivalent support. | SRC-03 |
| Vulkan allocation hooks and native build receipts are specific to Vulkan. UI telemetry has a fallback, but it does not establish guard parity. | Separate display telemetry from admission/stop evidence, and verify CUDA allocation coverage explicitly. | SRC-18 |
| Qwen4 Compact already uses the official adapter on 8083. Its installed launch discovery looks for `run-qwen4*.bat` and the q4_lite component. | The declared-component and exact-launch-binding work stays; the removed Qwen and Inkling entries are gone from the model list, while the existing official identity is preserved. | SRC-05 |
| Existing Ornith is **1.5 9B Q8**, with pinned Vulkan0, 128K context and custom binary/profile checks. | Introduce a separate 1.0/Q4 identity and validator. Do not repoint the existing profile or assume its MTP/template applies. | SRC-07 |
| The old `qwen4_runtime.py` describes a retired, larger llama.cpp route. | Keep it retired; it is not the Compact .strata route. | SRC-11 |
| Roots/origins, Python bundle versions and restore behavior reflect the original installation. DPAPI protection is CurrentUser-bound. | Provide a new-target installation descriptor and fresh local credential provisioning. A clone or copied credential is not a portable install. | SRC-08, SRC-09 |
| Source, packaged app helpers and the hash-pinned deployment snapshot are not all identical. | Qualify source, built package, deployment manifest and installed identity separately. Preserve old frozen evidence. | SRC-08, SRC-11 |

For example, `scripts/runtime/model_controller.py` and the frozen December 5 deployment copy have different blob identities; likewise the source and packaged `strata-latest.ps1`. This is a recorded packaging boundary, not permission to overwrite the snapshot or declare historical evidence invalid.

## 3. Architecture and contracts to preserve

### Installation and capabilities

Add a versioned installation descriptor for the new target: runtime root, owned model root, local controller origin, official component registry, credential reference and package manifests. Preserve the existing installation defaults and compatibility names, including `STRATA_*`. Do not broadly replace historical drive paths or make the old restore operation silently migrate the live installation.

A typed GPU record should carry adapter identity/LUID, vendor, backend device identity, dedicated memory and supported compute features. GTX 1660 Ti is a Turing SM75 device without Tensor Cores; do not infer RTX-only features from the architecture name alone. Device discovery, display, engine availability and measured qualification are separate states. Generic UI/history/benchmark code consumes declared capabilities, without model-name branches. [SRC-01, SRC-04]

For the father's Windows account, provision a new credential through a supported local setup flow and protect it for that user. The exact provisioning entry point is an implementation task. Never commit a key or assume the original account's DPAPI blob will decrypt on another machine. Reconcile the currently mixed 0.1.52/0.1.75.2 control-bundle references into one verified distribution contract. [SRC-09]

### Guard and allocation parity

Retain the existing `Policy` semantics: identity match, complete finite samples, freshness, available host RAM, commit, page pressure, dedicated/shared adapter use and explicit refusal. Use validated Windows LUID accounting where appropriate; any NVIDIA library supplement must be paired with the same selected device. Test absent, stale, malformed and wrong-device data.

The saved **200,000,000-byte** interactive RAM/commit thresholds remain unchanged. They are last-resort guard margins, not the proposed amount of OS headroom. Establish a larger feasible operating envelope from observed peak use, normal desktop workload and load transients. Benchmark policy remains distinct. Preserve all CyberTiel settings and the original AMD/Vulkan behavior. [SRC-01, SRC-03]

The managed llama.cpp guard does not automatically protect official Strata on 8083. Document and test the official component's own admission/stop behavior and any Interfence-side supervision needed for it. If the required measurements or ownership hooks are unavailable, report the profile as unqualified or unavailable. Do not claim CUDA admission/trim parity from Vulkan-only hooks, and do not route through the generic subprocess backend merely to escape `qwen_guard`.

### Engines, ownership and model transitions

Keep the shared controller on **8082**, its one private backend on **19082**, and the existing official adapter on **8083**. They are existing routes with mutual-exclusion requirements, not permission to keep two models resident. Managed loads, changes and retirement remain serialized through the controller.

At this baseline, the app requires positive refusal from the official peer before a conflicting managed action; unknown, occupied and live listener states refuse. `OfficialOwnerControl.stop()` has no pinned authorized stop route and currently refuses. The handoff must not describe automatic cross-engine stop as already implemented. Any future owned stop contract is a separately reviewed addition; retain the refusal until it exists. No fallback process killing or unowned extra server. [SRC-05, SRC-06]

On each future selection: validate model/profile/artifact and engine identity, establish the required owned idle boundary, admit against fresh memory evidence, load through the proper adapter, prove actual readiness, then accept requests. Before switching, prove process identity and full retirement, not only a closed port. Monitoring GETs remain read-only and never load or refresh idle time. A healthy controller is not proof of a ready model.

### Profiles and rollback

Give the new target distinct immutable profile revisions, with model revision, quantization, template, context, KV format, placement, batch/microbatch, CPU threads and optional features. Expose only capabilities the selected engine validates. Retain previous pointers and original hashes; changes apply on the next explicit load. The existing sampler editor and official effort revision helpers are useful foundations, not proof that these new controls are already supported or deployed. [SRC-10]

Install candidates side by side with official provenance, checksum verification, dependency/file manifests and a rollback pointer. Preserve custom guarded/MTP features when selecting a llama.cpp binary: a stock CUDA release is not an automatic replacement for a patched runtime. A `--help` check verifies flags, not GPU execution or memory fit. No automatic promotion.

## 4. Ordered work packages

Every package below is **done** in the tracker. The text keeps the original planning scope so the reviewed decisions stay traceable; the removed Inkling/Qwen specifics are historical and are no longer implemented.

### WP-01 — Installation and capability contract

**Depends on:** none. **Requirements:** REQ-01, REQ-02, REQ-06.

First implementation slice: define the typed installation/GPU capability records and a pure profile-to-backend compatibility resolver, with fixtures for the existing AMD machine, GTX 1660 Ti, a Tensor-Core NVIDIA device and unknown hardware. Keep executable discovery and hardware probes outside the pure resolver. Inventory hardcoded origins/roots, native snapshot provenance, local patches, bundle dependencies and CurrentUser credential setup.

Touchpoints: `backend_updates.py`, Rust `backends.rs` / `main.rs`, `restore_strata.py`, bootstrap/launcher configuration. Select module boundaries using the existing layout rather than introducing another control service.

**Exit:** unchanged AMD defaults are demonstrated; unsupported/unknown capabilities give explicit reasons; installation paths and credentials are references rather than copied secrets; a documented probe contract captures actual OS, SATA drive type/free space, driver and available memory without loading a model. Pure fixtures require no GPU, service, network or weights.

### WP-02 — NVIDIA telemetry and guarded admission

**Depends on:** WP-01. **Requirements:** REQ-03, REQ-05, REQ-06.

Extract/adapt the device-specific measurement boundary while retaining the current guard Policy. Audit `qwen36_allocation_guard.py`, `guarded_qwen_backend.py`, `routing_backend.py`, `native_allocation_runtime.py` and the existing Windows budget helpers. Define coverage for each official engine separately. Do not rename a device string and treat that as porting.

**Exit:** tests reject missing/stale/wrong-adapter data and preserve RAM/commit/page-pressure decisions. A route cannot advertise guarded CUDA without the required allocation/admission coverage. AMD behavior, thresholds and native profile invariants remain intact. Actual NVIDIA telemetry remains a hardware gate even when fixtures pass.

### WP-03 — Verified CUDA packages and build variants

**Depends on:** WP-01. **Requirements:** REQ-02, REQ-06, REQ-07.

Extend package discovery with explicit engine/backend/platform variants, official checksums and dependency validation. Preserve old engine IDs and pinned guarded runtimes. Establish the patched llama.cpp provenance before a CUDA build; qualify the standard SM75 candidate first. Add a CUDA-capable build path separately from the existing Vulkan-only native builder and preserve `built_not_model_qualified` until qualification.

For the official trials, the candidate had to include the upstream Turing shared-memory fix. Strata's 0.2.29 release and Qwen engine 0.1.77 were the reviewed reference, not authorization to install an unpinned latest binary. Those engines served the removed models; the delivered Ornith route uses llama.cpp b13146 CUDA 12.4 and does not need them. [SRC-15, SRC-16]

**Exit:** manifests identify artifact URL, immutable version, SHA-256, build/toolchain, dependencies and supported devices; bad hashes, missing DLLs and incompatible variants refuse; rollback preserves prior entries. No-model flag inspection and a successful build remain separate from GPU qualification.

### WP-04 — Exact model/profile contract

**Depends on:** WP-01. **Requirements:** REQ-01, REQ-04, REQ-05.

Add the declaration for MOD-03 with immutable upstream revision, exact bytes, SHA-256, format/template identity and supported engine capabilities. Resolve them before enabling acquisition. Keep planned/unqualified entries out of the active default choices.

Use a separate father-specific 4K profile. Implement the Ornith 1.0 Q4 validation path instead of modifying the fixed 1.5 Q8 validator. Preserve all existing catalog identities. MOD-01/MOD-02 declarations were removed with those models.

**Exit:** wrong revisions/templates/quantizations, missing mandatory files, unsupported launch components and out-of-budget profile requests refuse. Files and profile history remain immutable. Text-only intent is explicit; total selected file bytes and staging requirements are calculated from verified bytes.

### WP-05 — Official launch and lifecycle integration

**Depends on:** WP-02, WP-03, WP-04. **Requirements:** REQ-01, REQ-03, REQ-04.

Generalize `official.rs` discovery by declared engine family/component and exact per-profile launch binding. Validate executable, arguments, roots, profile/config ownership and component version. Preserve the official namespace and all existing controller/private-backend ownership. The Inkling component declaration was deleted with that model; the existing q4_lite identity remains.

**Exit:** offline fixtures prove inventory/monitor GETs cannot load, unknown listener states refuse, peer stop is not fabricated, and model changes cannot overlap residency. The UI distinguishes discovered, installed, compatible, unqualified, ready and refused states. Context health checks use the selected profile, while legacy CyberTiel's 131072 requirement stays scoped to CyberTiel.

### WP-06 — Offline integration and package reconciliation

**Depends on:** WP-02, WP-03, WP-04, WP-05. **Requirements:** REQ-03, REQ-06, REQ-07, REQ-08.

Run the repository's required CPU checks in a complete Windows checkout, then the relevant Rust tests. Add focused fixtures only for changed behavior; avoid tests that merely restate configuration constants. Reconcile the source commit, built EXE/helpers, deployment manifest and installation descriptor.

**Exit:** meaningful failure cases pass; existing AMD/profile/ownership behavior remains covered; all advertised files belong to the same reviewed candidate and rollback is demonstrable offline. A passing CPU suite is not a target-machine result. Do not enable GitHub Actions.

### WP-07 — Target-machine compatibility and usability qualification

**Depends on:** WP-06. **Requirements:** REQ-01, REQ-03, REQ-05, REQ-07, REQ-08.

Obtain the remaining hardware facts during an authorized read-only inventory, then conduct separately authorized installation/load trials at a verified owned idle boundary. Keep normal user applications running. Measure each selected model independently using the protocol below.

**Exit per model:** valid complete answers, bounded measured memory and commit, preserved guards, usable observed latency, correct load/readiness/cancellation and proven retirement. Record either qualified settings or the exact failure/refusal and the next changed hypothesis. Do not silently replace a selected model or claim a pass because another model passed. The owner's 30 tok/s decode threshold is part of this exit: a model below it is recorded as measured-but-not-viable unless a permitted optimization lifts it above the threshold. Ornith met it; the removed candidates did not.

### WP-08 — Conditional optimization

**Depends on:** WP-07. **Requirements:** REQ-02, REQ-07.

Prioritize settings and upstream builds: placement within measured RAM/VRAM, CPU thread count for the 5900X, batch/microbatch, supported KV choices and validated speculation. Compare the standard CUDA build against Vulkan with the same profile. The vendored GTX 16 warning suggests `CMAKE_CUDA_ARCHITECTURES=61-virtual;80-virtual` with `GGML_CUDA_FORCE_MMQ=ON` as a candidate; the compiler must still support 61 code generation. This is not a blanket CUDA 12 restriction on the 1660 Ti, nor a proven faster configuration. [SRC-04, SRC-18]

**Exit:** retain an optimization only with matched correctness and memory evidence plus a measurable useful gain. Custom kernel or streaming changes become a new bounded proposal only if profiling identifies a remaining bottleneck upstream options cannot address. If the upstream route is sufficient, close this package with that decision and measurements. The owner's >=30 tok/s decode threshold is the viability bar; every retained setting must be measured against it with the fixed 4K profile. If the physical ceiling is below it after upstream options are exhausted, close with the measured ceiling and the limiting factor rather than lowering the model/quant/context bar.

## 5. Qualification protocol and decision rules

This is a new, explicitly bounded **4K father-machine scenario**, not a relabeling of the existing near-128K/large-host benchmark. Keep the old protocol and CyberTiel results unchanged. Within any comparison, never reduce context, quantization, reasoning/output requirements or guard settings to manufacture a speedup.

Record for every candidate:

- Full hardware, OS/driver, storage medium and free space; source/build/component/model/profile identities; actual context and feature settings; normal desktop baseline memory.
- Cold and warm load time separately, prompt tokens, time to first visible answer, reasoning time when exposed, prefill/decode throughput, total generated tokens and completion status.
- Peak dedicated/shared GPU memory, available physical RAM, private working set, host commit, page faults/page-ins, disk read activity and latency across both load and generation. Keep sample timestamps and adapter identity.
- Complete outputs and checks for basic conversation, multi-turn context retention, a deterministic correctness task and the model's supported chat template. Do not accept reasoning-only, capped/truncated or malformed answers.
- Cancellation, guard refusal/stop behavior, error recovery and complete retirement before the next model. Retain failure evidence without replaying the same spent failure unchanged.
- **Viability:** pooled decode tokens per second for the fixed 4K text-only profile, compared with the owner's **>=30 tok/s** threshold. Report every position; a single best sample is not a viability result. If the threshold is missed, state the measured ceiling and the limiting factor (memory bandwidth, host RAM, SSD streaming, driver) from evidence.

For each proposed performance improvement, run matched **A/B then B/A** positions (or the declared equivalent), with identical prompts, context, output rules, feature choices and ordinary workload conditions. Report each position and pooled results, not only a best sample. State cold/warm cache conditions honestly; do not flush unrelated caches or close user applications to improve a score.

Before full runs, declare a bounded trial timeout and success criterion appropriate to the drive. No supported token/s or TTFT target has been selected by the owner. Record observed latency and flag whether it meets interactive use rather than inventing a promise. If sustained disk thrashing, unbounded commit, guard refusal or unreliable ownership occurs, stop and preserve the evidence. Change one justified factor before a retry.

Qwen and Inkling were removed by the owner after failing the threshold on this machine; optional future hardware changes, a different quant or a smaller model require their own decision; they are not prerequisites hidden in this plan. No RAM or NVMe purchase is assumed.

## 6. Tests, rollout and rollback

Future CPU commands from the repository, in a **complete** checkout with the documented dependencies:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B scripts/checks/check_repository.py
python -B -m unittest discover -s scripts/checks -p 'test_*.py'
cargo test --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml
```

Relevant suites include `test_model_controller`, `test_routing_backend`, `test_qwen36_allocation_guard`, `test_interactive_guard_settings`, `test_guarded_qwen_backend`, `test_native_allocation_runtime`, `test_owned_gpu_budget`, `test_native_workspace_build`, `test_restore_strata`, `test_model_library`, `test_official_owner_control` and profile-revision tests. Exercise failures, owner identity and rollback, not only happy-path parsing.

Rollout is staged: reviewed source -> verified side-by-side package -> offline compatibility receipts -> authorized target installation -> one-model qualification -> explicit selection of a measured profile. Existing app and runtime packages remain available. Rollback restores the previous immutable package/profile pointers at an owned idle boundary and verifies the resulting identity; it does not overwrite a loaded binary or delete model/user data.

For the planning PR, document structure, JSON references/dependencies, known repository paths, model selections, baseline pins and documentation-only changes were validated. After implementation the complete repository check, focused suites, the Rust official tests and a rebuilt release app were run on the target machine, and the live trials were run under a separate authorization and owned idle boundary. Historical December 6/8 test results and idle records are not new evidence; the qualification record above is the current evidence.

## 7. Decisions, unresolved inputs and risks

| ID | Decision or unresolved input | Handling |
| --- | --- | --- |
| DEC-01 | Preserve Vulkan/AMD while adding CUDA | New variants and capabilities; no reinterpretation of old IDs. |
| DEC-02 | Reuse upstream first | No custom kernels until WP-08 evidence. |
| DEC-03 | One selected model at a time | Existing queue, owned lifecycle and peer refusal remain authoritative. |
| DEC-04 | Begin with text-only 4K target profiles | Separate identities; preserve existing CyberTiel/Ornith profiles. |
| DEC-05 | Planning PR was the first deliverable | Delivered; implementation, tests and qualification are committed on `main` (`2d44905`, `0b94ab5`). |
| DEC-06 | Owner viability threshold: >=30 decode tok/s on the selected model | Hard WP-07/WP-08 acceptance input at the fixed 4K text-only profile; may not be met by changing model, quant, context, reasoning or guards. Ornith meets it at 42.8-44.7 tok/s. |
| DEC-07 | Owner removed Inkling 2 Mini SQ-10 and Qwen4 Compact (2026-12-10) | Only Ornith 1.0 9B Q4_K_M is declared, profiled and offered. Removed measurements stay in the qualification record; downloaded weights were not deleted. |
| OPEN-01 | SATA SSD or HDD, free space and Windows version | Resolved on the target: Windows 11 Pro 10.0.26300, SATA SSD. |
| OPEN-02 | Exact driver/toolchain and compatible official component | Resolved: driver 610.88 / CUDA 13.3; the official components served the removed trials only. The delivered Ornith route pins llama.cpp b13146 CUDA 12.4 and its cudart. |
| OPEN-03 | Required official-engine memory coverage and PLE behavior | Resolved by the removed-model trials and preserved in the qualification record; the delivered route uses the guarded llama.cpp telemetry. |
| OPEN-04 | Fresh credential provisioning and consistent control/Python bundle | Resolved for this machine during installation; portable provisioning remains repository guidance. |
| OPEN-05 | Acceptable actual latency for family use | Measured: Ornith 42.8-44.7 decode tok/s. The owner decides whether that is acceptable. |
| RISK-01 | 6 GB VRAM / 16 GB RAM limit and SATA working-set churn | Measure peaks and disk activity; decline infeasible profile rather than weaken guards. |
| RISK-02 | Source/package/snapshot mismatch | Explicit provenance and separate package acceptance in WP-06. |
| RISK-03 | Engine update loses local guard/MTP patches | Inventory required capabilities, compare manifests and keep rollback. |
| RISK-04 | Generic discovery conceals an unsupported launcher or stop route | Exact launch binding; preserve unavailable/refused states. |

## 8. Source register

Repository source links are pinned to the reviewed commit. Public release/model pages were checked on 2026-12-10 and must be resolved to immutable revisions before implementation acquisition.

| ID | Primary evidence |
| --- | --- |
| SRC-01 | [Repository invariants and checks](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/AGENTS.md) |
| SRC-02 | [Backend updates](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/backend_updates.py); [backend UI](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/interfence-engine/src/backends.rs) |
| SRC-03 | [Allocation guard and telemetry](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/qwen36_allocation_guard.py); [guarded runtime](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/guarded_qwen_backend.py) |
| SRC-04 | [Vendored CUDA device handling](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/native/llama.cpp/ggml/src/ggml-cuda/ggml-cuda.cu) |
| SRC-05 | [Official integration](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/interfence-engine/src/official.rs); [official ownership/refusal](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/official_owner_control.py) |
| SRC-06 | [Controller and retirement](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/model_controller.py); [backend routing](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/routing_backend.py) |
| SRC-07 | [Current Ornith identity](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/agentic9b_models.py); [fixed runtime profile validation](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/agentic9b_runtime.py) |
| SRC-08 | [Restore implementation](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/restore_strata.py); [original setup guide](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/SETUP-NEW-MACHINE.md); [deployment snapshot](https://github.com/jtmb/interfence-engine/tree/99973fbc315334df80bb4b4acc368c28ff29ef25/deploy) |
| SRC-09 | [App roots/origin](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/interfence-engine/src/main.rs); [launcher and DPAPI scope](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/strata-latest.ps1); [bootstrap](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/start_runtime.py) |
| SRC-10 | [Immutable profile versions](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/model_profile_versions.py); [editable profiles](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/editable_model_profiles.py); [official revisions](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/official_profile_revisions.py) |
| SRC-11 | [Current work at baseline](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/docs/CURRENT-WORK.md); [official Qwen record](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/docs/operations/2026-12-06-qwen4-official-engine.md); [retired Qwen runtime](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/qwen4_runtime.py) |
| SRC-12 | [Official Qwen4 Strata model card](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata) |
| SRC-13 | [Official Inkling 2 Mini Strata model card](https://huggingface.co/strata-engine/Inkling-2-Mini-Strata) |
| SRC-14 | [Official Ornith 1.0 9B GGUF repository](https://huggingface.co/ornith-ai/Ornith-1.0-9B-GGUF); [file listing](https://huggingface.co/ornith-ai/Ornith-1.0-9B-GGUF/tree/main) |
| SRC-15 | [Strata Turing fix and published 1660 Ti regression test](https://github.com/Niko1221/Strata/pull/8467) |
| SRC-16 | [Strata v0.2.29 release](https://github.com/Niko1221/Strata/releases/tag/v0.2.29) |
| SRC-17 | [Windows Qwen PLE memory report](https://github.com/Niko1221/Strata/issues/8645) |
| SRC-18 | [CUDA CMake](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/native/llama.cpp/ggml/src/ggml-cuda/CMakeLists.txt); [native build contract](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/build_native_workspace.py); [Windows GPU budgets](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/benchmarks/owned_gpu_budget.py); [allocation runtime](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/scripts/runtime/native_allocation_runtime.py) |


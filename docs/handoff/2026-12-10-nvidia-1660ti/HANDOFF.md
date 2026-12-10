# Fresh-session handoff: GTX 1660 Ti and three selected models

Date: 2026-12-10 (America/Toronto)

Status: planning PR only; **all implementation and target-machine qualification are pending**.

Reviewed base: `99973fbc315334df80bb4b4acc368c28ff29ef25` on `main`; tree `51f51a2652cd20d6853d48b65c0f8644b57b466b`.

## Read first

- [Repository instructions at the reviewed base](https://github.com/jtmb/interfence-engine/blob/99973fbc315334df80bb4b4acc368c28ff29ef25/AGENTS.md).
- [Main implementation plan, evidence and acceptance criteria](https://github.com/jtmb/interfence-engine/blob/docs/nvidia-1660ti-model-handoff-20261210/docs/planning/operations/2026-12-10-nvidia-1660ti-three-models.md).
- [Structured tracker](https://github.com/jtmb/interfence-engine/blob/docs/nvidia-1660ti-model-handoff-20261210/docs/handoff/2026-12-10-nvidia-1660ti/plan.json) and [validation record](https://github.com/jtmb/interfence-engine/blob/docs/nvidia-1660ti-model-handoff-20261210/docs/handoff/2026-12-10-nvidia-1660ti/VALIDATION.md).

The current deliverable is the reviewable documentation PR. It does not authorize implementation, weight acquisition, installation, service changes, activation or model trials. Preserve the plan's pending states when handing it to another session.

## Target and exact selections

The target is the owner's father's **GTX 1660 Ti with 6 GB VRAM, Ryzen 5900X, 16 GB DDR4 and SATA storage without NVMe**. SATA SSD versus HDD, free capacity, Windows version, driver and available memory remain unknown. Windows 10/11 x64 is proposed by the existing application's requirements, not confirmed by the owner.

| ID | Exact model artifacts and upstream repository | Planned route |
| --- | --- | --- |
| MOD-01 | `strata-engine/Qwen4-35B-A3B-Strata`: `Qwen4-35B-A3B-Compact.strata` (11.49 GB) **plus required** `Qwen4-35B-A3B-PLE-Q4.gguf` (11.52 GB) | Official Strata adapter; verified Qwen component |
| MOD-02 | `strata-engine/Inkling-2-Mini-Strata`: `Inkling-2-Mini-SQ-10.strata` (10.47 GB) | Official Strata adapter; verified Inkling component and launcher |
| MOD-03 | `ornith-ai/Ornith-1.0-9B-GGUF`: `ornith-1.0-9b-Q4_K_M.gguf` (5.63 GB) | Existing custom llama.cpp with a **new guarded CUDA profile** |

Qwen and Inkling are MoE selections; Ornith 1.0 9B is dense. Rounded publisher sizes total **39.11 GB decimal**, excluding runtimes, optional components, caches and download staging. These are neither memory requirements nor verified immutable byte counts. Resolve revisions, exact bytes and hashes before acquisition.

Initial qualification is **text only, 4,096 total context tokens and one model/request at a time**. No memory fit or speed is promised. Qwen's PLE working set and commit must be measured. Preserve existing profiles; the new Ornith 1.0 Q4 selection is distinct from the repository's fixed Ornith 1.5 Q8 profile. See the main plan's model cards and source register.

## First future implementation task: WP-01

After implementation is authorized, begin with an **offline installation/capability descriptor and pure compatibility resolver**. Keep executable discovery and hardware probes outside that resolver.

1. Inventory existing roots, origins, bundle dependencies, native snapshot provenance/local patches, package variants and CurrentUser credential provisioning. Preserve installed defaults and compatibility identities such as `STRATA_*`.
2. Define typed installation and GPU records: owned roots, controller origin, component/credential references, adapter identity/LUID, vendor, backend identity, dedicated memory and compute features. Represent unknown facts explicitly.
3. Add pure fixtures for the existing AMD machine, GTX 1660 Ti (SM75 **without Tensor Cores**), a Tensor-Core NVIDIA device and unknown hardware. Verify unchanged AMD selection and explicit reasons for unsupported combinations.
4. Document the later read-only inventory contract for OS, driver, available RAM, SATA medium and free space. The first slice needs **no GPU initialization, model loads, services, network or weights**.

Exit with a bounded reviewable descriptor/resolver change and meaningful offline fixtures. Do not start with a CUDA kernel, a live probe or replacing an installed binary.

## Pending work packages

| ID | Scope | Depends on |
| --- | --- | --- |
| WP-01 | Installation and capability inventory contract; pure compatibility fixtures | None |
| WP-02 | NVIDIA guard parity, identity-checked telemetry and official-engine coverage | WP-01 |
| WP-03 | Verified CUDA packages/build variants alongside Vulkan; dependencies and rollback | WP-01 |
| WP-04 | Exact model/profile metadata, required PLE and separate father-specific profiles | WP-01 |
| WP-05 | Official engine launcher and ownership integration, including Inkling | WP-02, WP-03, WP-04 |
| WP-06 | Offline tests and source/package/deployment reconciliation | WP-02, WP-03, WP-04, WP-05 |
| WP-07 | Separately authorized target-hardware compatibility and usability qualification | WP-06 |
| WP-08 | Conditional tuning supported by matched measurements | WP-07 |

## Source findings that must shape the implementation

- **Reuse upstream first.** Vendored `ggml-cuda` already supports SM75. `ggml_cuda_init()` detects GTX 16 hardware without Tensor Cores and describes an alternative MMQ build. Qualify standard CUDA first; compare upstream alternatives and Vulkan before proposing custom code. The alternative's older architecture-codegen requirement is not a blanket CUDA-version restriction on the 1660 Ti.
- **Guard parity is not present.** `qwen36_allocation_guard.NativeTelemetry` requires `_AmdWindows(0)` and the RX 7900 XT; preflight/runtime plans pin `Vulkan0`. `routing_backend.load()` uses `GuardedQwen` only for the guarded route. Do not bypass it through generic llama.cpp. UI telemetry fallback and Vulkan allocation hooks do not establish CUDA guard coverage. Official Strata needs its own explicit admission/stop coverage.
- **Packaging is a separate gate.** `backend_updates.release_plan()` currently selects Vulkan llama.cpp or HIP-RDNA3 Strata packages. Preserve official provenance, hashes, immutable side-by-side installs, guarded pins and rollback. `--help` proves flags, not GPU execution. `build.ps1` packages the app; the native workspace builder is Vulkan-specific.
- **A checkout is not a portable installation.** Runtime roots, origins, control/Python bundle references and CurrentUser DPAPI credentials need a new-target installation contract. Provision a fresh credential; do not copy another account's protected credential.
- **Source, app and snapshot differ.** Vendored native source is a snapshot with local patches. Source helpers, packaged app helpers and frozen deployment copies have differing identities. Reconcile the candidate explicitly; preserve the historical deployment evidence instead of treating it as current source or overwriting it.

The main plan's pinned source register supplies the exact files and symbols behind these findings.

## Invariants and ownership

Keep the shared controller on **8082**, its single private backend on **19082**, and the existing official adapter on **8083**, with mutual exclusion and positive peer-state checks. These routes do not permit overlapping model residency. Unknown, occupied or live peer states refuse conflicting actions.

`OfficialOwnerControl.stop()` has no pinned authorized stop route and currently refuses. **Automatic peer stopping is not implemented.** Preserve that refusal until a separately reviewed owned stop contract exists; do not invent a stop command or kill another process. Queue managed loads/switches/activation and prove process identity plus full retirement. A closed port alone is insufficient. Monitoring GETs must never load a model or extend idle time.

Preserve existing AMD/Vulkan behavior and all CyberTiel invariants, including its 131072 context and fixed settings. Keep the saved **200,000,000-byte** interactive RAM/commit thresholds unchanged and benchmark policy distinct. Required telemetry stays finite, complete, fresh and device-matched; unavailable measurements refuse. Normal user applications remain running during future trials.

## Verification and remaining decisions

This handoff is documentation, not implementation evidence. Consult the validation record for checks actually performed on the planning PR. A separate **complete Windows checkout/full CPU suite and Rust verification**, package reconciliation, actual NVIDIA telemetry and target-machine trials remain pending. The selected local source subset cannot establish a full build or installation result.

Future repository checks, after implementation and in the documented environment:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B scripts/checks/check_repository.py
python -B -m unittest discover -s scripts/checks -p 'test_*.py'
cargo test --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml
```

`check_repository.py` requires PowerShell; report missing dependencies honestly. Ordinary checks remain CPU-only. GPU/model trials require separate authority and an owned idle boundary; GitHub Actions stays off. Historical December 6 idle observations and earlier test counts are **not current live evidence**.

Resolve storage medium/capacity, OS/driver, compatible official Inkling component, complete NVIDIA/official guard coverage, new-account credential setup and actual usable latency. Each model can pass or fail independently. Keep failures and complete correctness/memory/retirement evidence. WP-08 requires matched A/B then B/A evidence; no automatic promotion, guard weakening or assumed RAM/NVMe purchase.

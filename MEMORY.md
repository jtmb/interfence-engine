# Shared repository memory

This short index points to durable, source-backed project decisions shared by Codex and OpenCode. Keep active assignments and current acceptance status in the project handoff. Existing ChatGPT memory remains intact.

## Notes

- [Disposable artifacts live in the repository artifacts folder](docs/memory/artifact-root.md)

- [Standalone extraction keeps the monorepo as upstream](docs/memory/standalone-extraction.md)

- [Native allocation bundles live under D: and no runtime reads H:](docs/memory/native-allocation-root-d.md)

- [OpenCode reaches the local controller through provider strata](docs/memory/opencode-strata-provider.md)

- [The adaptive mapped profile runs at 43-48 tok/s, not 70-75](docs/memory/adaptive-mapped-profile-throughput.md)

- [Abliterated Ornith builds can drop the MTP block - check the tensor count](docs/memory/ornith-abliterated-mtp-variants.md)

- [Qwen4 needs a resident PLE table, a qwen4exp engine, and no MTP sidecar](docs/memory/qwen4-resident-ple-engine-no-mtp.md)

- [The official Strata engine runs Qwen4 about 3x faster than llama.cpp on this card](docs/memory/qwen4-official-strata-engine-3x.md)

- [The official Strata q4_lite engine loads only .strata packs, so third-party GGUFs run on llama.cpp](docs/memory/strata-engine-loads-only-strata-packs.md)

- [CyberTiel adapts request admission, not GPU weight placement](docs/memory/cybertiel-fixed-gpu-placement.md)

- [Restoring historical H-drive profile bytes does not qualify them](docs/memory/h-drive-snapshot-historical-only.md)

- [Keep the November domain-v2 predeclaration immutable](docs/memory/cybertiel-domain-v2-predeclaration-immutable.md)

- [Memory guards separates saved loading, physical RAM adaptation, and GPU admission](docs/memory/memory-guards-residency-status-contract.md)

- [Deployment verification reports drift without refreshing metadata](docs/memory/deployment-verification-read-only.md)

- [The December 5 retrospective delivery is source-only](docs/memory/december-5-retrospective-source-only.md)

- [Interactive load fallback selects one verified recipe and never retries after refusal](docs/memory/interactive-load-fallback-guard-invariant.md)

- [Admission marker file existence is not a live admission](docs/memory/admission-marker-liveness.md)

- [The rebuilt cold-boundary native bundle stays offline until the owner authorises an install](docs/memory/cold-boundary-candidate-stays-offline.md)

- [The physical-RAM pacing gate stays default-off until a gate-enabled load is authorised](docs/memory/physical-ram-pacing-gate-default-off.md)

- [The public fast identity may declare the ready-only working set control but never a startup cap](docs/memory/ready-only-working-set-public-fast.md)

- [The Host-RAM synthetic fixture budget stays consumed without receipts](docs/memory/host-ram-fixture-budget-consumed.md)

- [Host-RAM comparison positions keep strict and saved guards independent](docs/memory/host-ram-dual-guard-position.md)

- [Profile revisions publish atomically with a hard link and never replace existing bytes](docs/memory/immutable-model-profile-revisions.md)

- [Cargo 1.100.1 nests the Windows build icon under the package name; resolve both exact layouts and fail closed](docs/memory/windows-cargo-icon-layout.md)

- [Backend working-set status admits one fresh sample of the exact active backend](docs/memory/backend-working-set-sampled-status.md)

- [Ready-only working-set control needs unambiguous copy confirmation for each load](docs/memory/ready-only-working-set-copy-confirmation.md)

- [Residency needs an exact loaded boolean, and the next load needs the exact resolved revision](docs/memory/residency-and-managed-history-fail-closed.md)

- [Verify the native workspace trusted anchor and every ancestor before resolving or reading it](docs/memory/native-workspace-anchor-containment.md)

- [The expert placement apply boundary refuses non-fitting diagnostics and counts saved CPU experts against RAM](docs/memory/expert-placement-reserve-refusal.md)

- [A gate/up expert layer is placeable only with both tensors, and duplicate GGUF tensor names are refused](docs/memory/expert-placement-gate-up-pair-completeness.md)

- [The official launcher's initial and redirected working directories are validated from the drive/share anchor down before any probe or spawn](docs/memory/official-launcher-cwd-ancestry.md)

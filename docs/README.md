# Documentation

Delivered NVIDIA/CUDA work (2026-12-10):

- [GTX 1660 Ti NVIDIA/CUDA plan, scoped to Ornith after owner removal of Inkling/Qwen](https://github.com/jtmb/interfence-engine/blob/main/docs/planning/operations/2026-12-10-nvidia-1660ti-three-models.md)
- [Ornith qualification record](https://github.com/jtmb/interfence-engine/blob/main/docs/operations/2026-12-10-nvidia-1660ti-qualification.md)
- [Fresh-session handoff and delivered tracker](https://github.com/jtmb/interfence-engine/blob/main/docs/handoff/2026-12-10-nvidia-1660ti/HANDOFF.md)

Start with [usage](operations/usage.md) and [status](operations/status.md).
Current operational guides are:

- [Models and shared lifecycle](operations/models.md)
- [Bootstrap](operations/bootstrap.md)
- [Kali OpenCode](operations/opencode-kali.md)
- [CyberTiel OpenCode integration](operations/2026-11-08-cybertiel-opencode-integration.md)
- [interfence-engine](operations/interfence-engine.md)
- [Isolated model library, backend updates and startup](operations/2026-11-09-model-library-backends.md)
- [Model-picker curation:45 profiles to seven](operations/2026-11-09-model-picker-curation.md)
- [Configurable interactive memory guards](operations/2026-11-10-configurable-interactive-guards.md)
- [CyberTiel load repair and native loading overlay](operations/2026-11-10-cybertiel-load-progress.md)
- [CyberTiel retry recovery without a manual reset](operations/2026-11-10-cybertiel-retry-recovery.md)
- [Native benchmarking workspace and charts](operations/2026-11-10-benchmark-workspace.md)
- [Modular benchmark discovery, capabilities and extension registries](operations/2026-11-10-modular-benchmarks.md)
- [Interactive residency audit, adaptive backpressure and real commit blocker](operations/2026-11-10-interactive-residency-repair.md)
- [File-backed weight residency instead of private copies](operations/2026-11-10-file-backed-residency.md)
- [Proactive owned-model physical residency after the renewed RAM stop](operations/2026-11-10-proactive-physical-residency.md)
- [Residency recovery accounting and frozen-failure replay](operations/2026-11-10-residency-recovery-accounting.md)
- [Measured native workspace reclamation and remaining commitment](operations/2026-11-10-native-workspace-measurement.md)
- [Persistent GPU allocation/private-commit attribution](operations/2026-11-10-persistent-allocation-commit.md)
- [Vulkan allocation/bind/map isolation and deferred-free treatment](operations/2026-11-11-vulkan-call-commit.md)
- [Mapped-buffer/free-order and descriptor-retirement controls](operations/2026-11-11-mapping-descriptor-lifecycle.md)
- [System-wide commit, delayed release and correction of flush attribution](operations/2026-11-11-host-commit-delayed-release.md)
- [Persistent allocation audit and capacity-preserving sparse backing experiment](operations/2026-11-11-persistent-sparse-capacity.md)
- [Native GGML sparse cache range coverage, zeroing and compute validation](operations/2026-11-11-native-sparse-kv-ranges.md)
- [Q8 attention gate: preserved dense-reference failures and typed controls](operations/2026-11-11-sparse-q8-attention-gate.md)
- [Exact GPU input readbacks, literal CPU replay and attention-only dispatch isolation](operations/2026-11-11-attention-input-dispatch-isolation.md)
- [Attention correctness repairs and bounded dense/sparse Q8 lifecycle](operations/2026-11-11-attention-correctness-q8-lifecycle.md)
- [Opt-in llama cache allocation, normal-graph admission and canonical cache state I/O](operations/2026-11-11-llama-cache-adapter.md)
- [Real scheduler, request callback lifetime and complete saved KV footprint](operations/2026-11-11-scheduler-cache-footprint.md)
- [Native rotation gate: exact inputs, packed-Q8 failure and request-boundary blocker](operations/2026-11-11-native-rotation-gate.md)
- [Actual Q8 reciprocal trace, exact packed correction and remaining attention failure](operations/2026-11-11-q8-reciprocal-attention-gate.md)
- [Actual attention I/O and existing split results isolate the remaining error](operations/2026-11-11-attention-io-isolation.md)
- [Untraced dense rotation passes; sparse allocation-object limit blocks the pair](operations/2026-11-11-native-attention-value-pass.md)
- [Bounded sparse backing passes full rotation; HTTP and live-model gates remain](operations/2026-11-11-sparse-backing-batches.md)
- [Opt-in pre-prepare pressure gate: native queue/HTTP test with a simulated model](operations/2026-11-11-request-pressure-boundary.md)
- [Launch admission and real bounded native cache/recurrent/sampler owner checks](operations/2026-11-11-request-launch-native-state.md)
- [Native sampler-view regression fix and actual MTP/slot control-owner checks](operations/2026-11-11-sampler-MTP-slot-owners.md)
- [One-shot MTP host-control checkpoint and native exception-cleanup qualification](operations/2026-11-11-MTP-host-control-checkpoint.md)
- [Actual CPU partial-decode context and speculative-owner recovery](operations/2026-11-11-CPU-partial-context-recovery.md)
- [Actual CPU MTP process/draft/accept recovery and partial-result boundary](operations/2026-11-11-MTP-processing-recovery.md)
- [Static CPU to pinned Vulkan operator bridge prerequisite](operations/2026-11-11-static-vulkan-bridge.md)
- [Actual GPU-backed target/draft MTP contexts and checkpoint refusal](operations/2026-11-11-GPU-MTP-contexts.md)
- [GPU partial-compute state restore at an owned microbatch boundary](operations/2026-11-11-GPU-quiescent-checkpoint.md)
- [Actual server request ownership and production checkpoint-cost refusal](operations/2026-11-11-server-ownership-and-checkpoint-costs.md)
- [Prompt cache enabled for CyberTiel, with cold-prefill tradeoff](operations/2026-11-12-prompt-cache.md)
- [70 TPS and prompt-cache recovery: GPU driver root cause](operations/2026-11-13-70tps-driver-recovery.md)
- [Source and runtime inventory: what is tracked vs deployed](operations/2026-11-12-source-inventory.md)
- [Recovering a wiped Strata root from this repository](operations/2026-11-12-recovery.md)
- [Cleanup: rehearsal artifacts and untracked model copies](operations/2026-11-12-cleanup.md)
- [CyberTiel performance handoff: prompt cache works, 3x decode regression open](handoff/2026-11-12-cybertiel-performance/HANDOFF.md)
- [Ornith RDNA3 research toward120TPS](research/2026-11-09-ornith9b-rdna3-120tps.md)
- [Ornith incorrect-code audit and quality-preserving validation plan](research/2026-11-10-ornith-correctness-quality-preserving-plan.md)

Benchmark work uses [protocol](benchmarks/protocol.md) and the preserved
[dated results](benchmarks/results/README.md). The focused CyberTiel runbook is
[cybertiel-benchmark](operations/cybertiel-benchmark.md).

`history/` contains only provenance records needed by repository checks.
Outdated plans, research notes and operational logs were removed in the
2026-11-08 cleanup; benchmark results and their summaries were retained.


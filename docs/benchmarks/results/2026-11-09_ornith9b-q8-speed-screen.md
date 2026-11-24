# Ornith1.5-9B Q8: no validated100TPS upgrade

The subsequent [LM Studio/GPU-path investigation](2026-11-09_ornith9b-lmstudio-gpu-parity.md)
preserves this initial nine-pilot checkpoint and adds seven rejected pilots. It
found native target-GPU sampling was disabled by positive reasoning budgets;
requested GPU flags below are not proof that target sampling stayed on the GPU.

## Decision

**The owner's100TPS floor and request to push higher are not qualified.** The
fastest complete raw answer reached106.18 generated tokens/sec but failed the
independent coding oracle. The best independently correct standalone pilot was
85.46TPS. These are unpaired observations, not an accepted speed upgrade or
repeatability claim. No matched control arms were spent and no speed profile or
OpenCode default was promoted.

## Exact scope

- AMD Radeon RX7900XT, approximately20GiB dedicated VRAM, not an XTX.
- Publisher-pinned Ornith-1.5-9B Q8_0:9,786,060,384 bytes, full SHA-256 verified
  (`22086870b009dbe9815ee752c48a82de930118a7c5ce5599590892ae03b8b010`).
- Same pinned llama.cpp b11988 executable; no backend/driver/clock/pagefile change
  by the agent. No model conversion or further quantization.
- Context131072, one slot, target and MTP K/V Q8_0, thinking enabled,
  temperature0.6/top_k20/top_p0.95, seed42, output cap8192.
- Same frozen half-open interval task, independent600 randomized cases and
  large-endpoint oracle. The explicit list-of-pairs clarification was unchanged.
  Prompt SHA-256:`ec4047cb2042feb1bdea216f07e4b9dadd208ae26ac950d9e908ee68f3fc7d85`.
- Shared controller8082 owns the sole private backend19082. No parallel/raw
  inference server was launched.

Rates below are **reasoning-inclusive native engine decode**, computed from raw
native counters, not final-code-only throughput or end-to-end tool-workflow speed.
Input was182 tokens: this is not occupied-near128K acceptance. Failed/truncated
rows have no eligible correct-coding rate.

## Every pilot

All runs are dated2026-11-09, America/Toronto. All used the changed non-mmap,
no-host, host-cache0/recurrent-checkpoints0 allocation. GPU sampling is an
experimental target-sampler flag; real native MTP draft/acceptance counts were
recorded rather than inferred from profile names.

| Toronto start | MTP | GPU sampler | Physical ubatch | Positive thinking budget | Raw TPS | Outcome |
| --- | ---: | :---: | ---: | ---: | ---: | --- |
|17:30:30|3|Yes|256|Unrestricted within8192|95.96|Output cap; no final code|
|17:33:49|4|No|256|Unrestricted within8192|81.95|Output cap; no final code|
|17:37:24|6|No|256|4096|85.46|Natural stop; independent oracle passed|
|17:38:54|3|Yes|256|4096|106.18|Natural stop; subtraction oracle failed|
|17:40:47|2|Yes|256|4096|103.62|Natural stop; subtraction oracle failed|
|17:42:33|3|Yes|256|6144|100.93|Natural stop; subtraction oracle failed|
|17:53:03|4|Yes|256|6144|Unavailable|Shared-GPU-growth guard before a token|
|17:59:48|6|Yes|32|6144|67.60|Natural stop; independent oracle passed|
|18:02:36|4|Yes|32|6144|72.83|Natural stop; independent oracle passed|

The wrong answers treated subtraction endpoints incorrectly despite the frozen
half-open contract. They are retained as failures, not repaired by the agent or
relabelled as correct throughput. All three correct pilots passed600 randomized
cases and the large-endpoint check. No spent configuration was replayed unchanged.

The4096/6144 settings are explicitly positive reasoning budgets, leaving room for
final code inside the original8192 total cap. Thinking was not disabled. This is
a reasoning/quality/latency tradeoff, not an increased output allowance or changed
oracle. Future matched requests must use the same budget in both arms.

## Native OpenCode and memory observations

Three real native workflows used actual read/write/shell tools and independently
checked the edited file:

1. Default-allocation/no-MTP: wrote code but omitted level filtering, failed to
   repair it, then stopped on the unchanged shared-GPU-growth guard.
2. Pageable/MTP2/ubatch256: visible and independent tests, failure→edit→pass order,
   protected files, model routing and clean lifecycle passed. Exact final-marker
   reply failed because the answer added prose/formatting.
3. Pageable/MTP6/GPU-sampling/ubatch32/thinking budget6144: the same coding/tool/
   lifecycle checks passed, but exact final-marker-only output again failed.

These establish useful real tool execution and code correctness in two workflows,
not full strict native acceptance, broad agent reliability or100TPS.

The original allocation retained substantial host memory and crossed the128MiB
sustained shared-GPU-growth gate. Non-mmap/no-host and disabled host prompt/state
caches improved the observed memory behavior without changing weight/cache
precision. A later host restart was inspected: no orphan model/listener remained,
source hashes matched, and the controller was restored unloaded. Completed runs
were not repeated. The fresh low shared-memory baseline exposed another growth
stop before generation in the distinct MTP4/GPU-sampling trial.

The ubatch32 candidate reduced host-buffer reservation and subsequently completed
the guarded pilots and native workflow. Logical batch1024 and context131072 were
unchanged. It has a prefill tradeoff: observed short-prompt prefill was about
210–214tok/s and TTFT0.88–0.89s, versus roughly850–970tok/s and0.19–0.22s in earlier
ubatch256 pilots. This is not a matched isolated prefill comparison; host state
also changed across the restart. Do not attribute cross-run rate differences to
one flag or automatically promote the smaller batch.

## Safety, evidence and remaining work

Every started engine and action/telemetry worker positively retired, including
the resource-stopped cases. Hardware event samples reported no new errors. No
guard threshold was reduced: performance profiles retained strict benchmark
admission/live policy and the1GiB dedicated-GPU reserve; interactive physical-RAM
admission remains the owner's200,000,000 bytes. No old stopped admission was erased
to force a retry.

The first native harness also exposed a report-reader defect: the public guard
snapshot has `report`, not `output`. The reader and CPU contract tests were fixed;
an append-only reconciliation records the real resource/correctness failure.
The original failed result was preserved and was not rerun unchanged.

Private run directories are under`D:\Codex\strata\benchmarks\2026-11-09`.
`D:\Codex\strata\model-setup\2026-11-09-agentic9b\observed-pilot-ledger.json`
indexes every pilot, its correctness, counters, memory extrema and retirement.
Raw prompts, generated code, reasoning, credentials and native logs stay out of Git.

Current runtime source is`D:\Codex\strata\runtime\ornith9b-u32-2026-11-09`;
earlier hash-pinned deployments/profile/catalog receipts remain rollback evidence.
Ornith is controller-registered as exploratory choices, not an accepted default.
The final observed controller is available, idle and unloaded. Strict marker
compliance, matched100+TPS acceptance, ordinary user-client alias rollout and the
requested retirement of other owned9B assets remain open. Existing defaults,
Empero's owned copy and LM Studio originals have not been removed or rewritten.

## Final CPU verification and reconciliation

The expanded aggregate suite scheduled138 tests:137 passed and one Windows
ownership/benign-child test was deliberately skipped to avoid taking the live
controller mutex. Repository checks passed95 Python files,20 skills and22
PowerShell files. These are source checks, not an additional inference trial or
qualification. All16 deployed source files match their pinned hashes and current
source; a final authenticated snapshot confirmed zero in-flight requests, no
model process and no private-backend listener. Empero's original profile hash,
catalog registration and owned9,786,060,096-byte file remain intact.

The aggregate tests reconciled16 of their own synthetic fixture directories.
Seven older native-fixture `tmp` directories (130,004,896 bytes in total) remain:
the original protected target, one further exact-contents precondition failure,
and five targets whose active-reference check could not inspect two same-user
processes. No deletion was attempted on these targets and no alternate removal
was tried. Their exact paths and retention reasons are in the private
`final-scratch-reconciliation.json`; generated answers, logs, timing evidence,
profiles, acquisition receipts and resource-stop witnesses are preserved.

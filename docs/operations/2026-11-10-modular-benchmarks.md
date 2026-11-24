# Modular benchmark workspace — 2026-11-10

## Delivered correction

The owner explicitly rejected a fixed model list and required **everything we
design to be modular**, including future work. The standing rule is preserved in
the monorepo and Strata Workbench `AGENTS.md` files.

The installed native **Benchmarks** workspace now discovers registered public
models and capabilities on every read. It has no fixed model-count limit, model-
name/family/size branches, preferred-model sorting or model-specific summary cards.
Generic cards show compatible models, suites and saved results; the picker has
search, select-all/clear and explicit unavailable reasons. Chart labels, model
filters and dataset/setup controls use metadata. A temporary discovery failure
does not discard the user's selected models/suite/sample count.

The observed catalog has15 entries: seven compatible owned native profiles and
eight historical LM Studio entries unavailable under the existing owned-library
policy. These are observations, not limits. Private research variants remain
outside the public picker. No model assets, catalog entries or profiles changed.
The native screenshot shows all seven compatible choices and the expandable
eight-entry unavailable section. CPU fixtures exercise12 models, including models
registered after the manager starts, without generic code changes.

## Extension boundaries

- `scripts/runtime/benchmark_registry.py`: `register_suite(Suite(...))` registers
  prompt/scoring behavior, required capabilities, dataset and sample-control
  metadata. `register_adapter(adapter)` supplies backend capabilities, effective
  parameters, payload construction, route and bounded response-event decoding.
  Existing Strata/llama.cpp protocols use `OpenAIChatAdapter`; a synthetic non-SSE
  adapter also passes the same orchestration tests.
- Model profiles may declare `benchmark.capabilities` (boolean capability map)
  and `benchmark.max_output_tokens`. `thinking_control:false` omits that request
  option; `text_chat:false` explains why a text suite is unsupported. A declared
  output limit reduces the request cap without mutating the profile. Missing
  metadata inherits the backend's existing request defaults.
- `scripts/runtime/benchmark_history.py`: `register_history_source(source)` adds
  a read-only normalized history loader. The original Ornith ledger parser lives
  only here; it does not define live model support, UI defaults or normal execution.
- Generic orchestration lives in `benchmark_service.py`, not model-name branches.
  The controller's public catalog remains authoritative. A new model on a
  supported runtime needs normal catalog/profile registration, not service/UI
  edits. A genuinely new backend must implement the runtime and protocol adapter;
  registration alone cannot make an unsupported backend execute. Dataset-specific
  acquisition/parsing remains isolated in `benchmark_datasets.py`.

`GET /v1/benchmarks` now includes model availability, capabilities, supported suites,
reasons, effective parameters and explicit resource/time limits. Suite metadata
drives the native controls. New run results use protocol2 with per-model
`effective_parameters` and `comparison_key`; charts do not merge differing
request parameters into one ostensibly matched group. Old results retain their
original protocol/evidence rather than being rewritten.

## Safety and preserved evidence

There is no model-count cap. The one-hour job and180-second request limits remain.
Estimated output is the larger of3GiB or4MiB per requested task plus8MiB per model
and16MiB overhead. Admission preserves15GiB on C: and15GiB on D: after the estimate.
Ownership, shared controller gate, authentication/origin, benchmark telemetry,
explicit run/download confirmation and positive retirement are unchanged.
Interactive RAM/commit defaults remain200,000,000 bytes and apply on the next load.

All21 actual imported rows remain. They are a subset of the23-pilot research
record, not synthetic examples. Ornith best correct unpaired85.4554TPS, fastest
rejected140.6967TPS and latest completed130.7607TPS/incorrect are unchanged.
There is no qualified quality-preserving120TPS result or new model-quality score.
Performance/MMLU/GSM8K suites remain available; the quality screens are sampled
0-shot generated-answer protocols, not official leaderboard scores. HumanEval/
model-generated-code execution is not implemented.

## Installation and verification

Current21-file deployment:
`D:\Codex\strata\runtime\modular-benchmarks-2026-11-10`.
Relative to the prior19-file deployment, only `benchmark_service.py` and
`benchmark_datasets.py` changed; `benchmark_registry.py` and `benchmark_history.py`
were added. Original descriptors/deployments are retained. The installed app is
`D:\Codex\strata\interfence-engine\interfence-engine.exe`, SHA256
`471297443b30da838223bbee87cf4eb4179967967dc0045a8b684501a76d6883`.
Previous app SHA256
`c97f560b69e6c8a97ddf5e94a70c7c7d76fef69517d85c62839018ee84be83b5`
is preserved as `interfence-engine.before.exe` in the receipt directory.

The exact UI process was closed gracefully and the owned controller retired only
after authenticated idle/unloaded/no-job checks. The reviewed descriptor was
activated through the existing lifecycle launcher, retaining the original
unloaded selection and300-second idle timeout. The native app was launched with
`--no-startup-load --benchmarks`. A first strict window-count assertion stopped
before any runtime change because an unnamed helper window was visible; the
follow-up inspected status/identity/hashes and targeted only the titled main
window. That refusal receipt is retained, not hidden or deleted.

- **213 CPU tests passed; one deliberate live-ownership skip (214 scheduled).**
- **20 Rust tests passed**, release/locked/offline; final build has no warnings.
- Repository checks: **113 Python files,20 skills,22 PowerShell files**.
- Tests cover12 models, late registration, capability/unknown-backend reasons,
  additional suite/protocol/history adapters, non-SSE decoding, per-model request
  limits, preserved selection on discovery failure and responsive native layout.
- Installed read-only API/native captures: dynamic15/7 catalog counts, three
  suites,21 retained rows, working select-all/clear, expanded unavailable reasons
  and generic comparison/model filters with actual retained bars. No run/download
  control was activated; no benchmark/setup job, zero inference, no loaded model.
- Protected hashes include the catalog, public/private profiles, guard settings,
  original ledgers/fences and protected credential; absent app preferences remain
  absent. Previous binary/descriptor/source remain available for rollback.

Receipts, source hashes, tests and native capture:
`D:\Codex\strata\model-setup\2026-11-10-modular-benchmarks-v1`.

**Not exercised:** real model benchmarking, dataset download/conversion, hardware
cancellation or full standardized evaluations. No model was loaded, inference
sent, dataset downloaded, research sweep resumed, commit/push/publication or CI
run performed for this correction. Source tests and native read-only acceptance
are not live model-execution or capability acceptance. See the
[initial delivery](2026-11-10-benchmark-workspace.md) for dataset pins and retained
historical evidence.

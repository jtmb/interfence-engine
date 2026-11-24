# 9B agentic comparison — preparation

**Superseded priority:** the owner subsequently selected Ornith, requested removal
of the other owned9B models and set a100TPS target. Follow the
[selected-model plan](2026-11-09-ornith9b-target.md). The preparation evidence below
is historical, not an instruction to download/test more models.

The owner approved acquiring Ornith-1.5-9B and Qwopus3.5-9B-Coder Q8_0,
then comparing real native OpenCode tool/coding workflows against the installed
Empero Qwen3.8-9B-Distill Q8_0. **No model-quality winner or speed improvement has
been established.** Acquisition completion/full integrity and real-model trials
remain pending at this preparation checkpoint.

## Preserved settings

- Independent permanent assets: `F:\Strata-data\models`; LM Studio is untouched.
- Original Empero profile, existing catalog entries and defaults stay unchanged.
- Evaluation uses separate bounded guarded clones: context131072, Q8_0 K/V,
  temperature0.6, thinking enabled, 8192 output tokens per turn, drafting off.
- Interactive physical-RAM cutoff remains the owner's200,000,000 bytes.
  The evaluation-only clones retain the existing stricter benchmark policy.
- Trial order is Empero, Ornith, Qwopus, Qwopus, Ornith, Empero, Empero, Ornith,
  Qwopus. Each requires real reads/edits/shell tests, initial failure then repair,
  independent correctness, exact routing and positively retired native lifecycle.
- This is a short synthetic coding workflow, not SWE-bench, broad agent quality,
  occupied-near128K acceptance or an automatic default promotion.

## Verified preparation

`agentic9b_models.py` pins immutable publisher revisions, artifact sizes and
full SHA-256 values. Its owned resumable acquisition does not load models.
`agentic9b_runtime.py` pins separate control/candidate profiles and preserves
the original control identity. `agentic9b_setup.py` stages reviewed profiles and
append-only catalog changes, with an explicit reversible idle-boundary activation.

Ornith's embedded GGUF template is not byte-identical to its pinned publisher
Jinja. The diff contains the embedded Unsloth compatibility changes: initial
system/developer merging, more tolerant tool-argument handling, and relaxed
message-role/no-user checks. Eight ordinary tool/conversation renders matched
the publisher template with thinking on/off. Two developer-role cases rendered
with the embedded version while the publisher template rejected that role.
The embedded template is explicitly hash-pinned; there is no silent override.
These CPU Jinja checks do not establish native minja/parser or model quality.

Native OpenCode2.2.5 CPU-only scripted qualification passed real read/write/shell
round trips, failing-test recovery, final tool-read marker, exact selected/wire
model identity, temperature/thinking/output-cap observation, SSE capture, and
owned-client cancellation. Real goal/MCP startup plugins were disabled and goal
RPC was mocked; no real inference or controller load was used by this check.
Auxiliary title generation is mocked, and evaluation transport retries are
disabled rather than replaying a safety/unknown runtime failure automatically.

The focused CPU suite ran129 tests:128 passed, one live-controller-mutex fixture
was deliberately skipped. Repository checks passed94 Python source files,
20 skills and22 PowerShell files. Runtime guard and client/source checks are not
substitutes for the pending real-model comparison.

## Private evidence and remaining work

Acquisition/template/native-fixture receipts are under
`D:\Codex\strata\model-setup\2026-11-09-agentic9b`.
Raw model trials belong under `D:\Codex\strata\benchmarks\2026-11-09`.

Complete acquisition and full-file integrity, inspect all completed GGUF metadata
and templates, stage/review/activate only at a freshly confirmed idle unloaded
boundary, then run the declared comparison. Keep every failure. Stop on resource,
ownership or unknown-runtime failures rather than weakening a guard or replaying
unchanged. Tune MTP/speed only after justified quality evidence.

No evaluation registration, source activation, model load, promotion, commit,
push or publication was performed at this preparation checkpoint.

Cleanup reconciliation found four native-fixture temporary directories containing
three Bun-extracted support files each (18,572,128 bytes per directory), not empty
scratch. The first empty-directory safety assertion failed before any deletion;
that exact `cpu-native-ebf18d6b/normal/tmp` target is protected from retry. No files
were removed. The external cleanup exception receipt lists every retained path;
qualification reports, raw native events and failure/cancellation proof remain.

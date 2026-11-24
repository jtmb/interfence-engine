---
name: strata-repository
description: Organize Strata source, documentation and project skills, and run CPU-only repository checks without touching the model or private runtime state.
---
# Strata repository work

Use the root AGENTS layout. Keep user entry points at root, implementation in
scripts/runtime, current experiments in scripts/benchmarks, ordinary checks in
scripts/checks and historical non-runnable source in scripts/history. Documentation
belongs under its existing operations/benchmarks/plans/research/history category.
Update internal links, launcher forwarding and manifest provenance after moves.

Run `scripts/checks/check_repository.py` and the benchmark-analysis unit tests with
the installed D: Python, `-B`, and bytecode disabled. These checks must never import
or start the GPU engine. Validate changed skills with the bundled Skill Creator
quick_validate.py. Review descriptions against actual task routing; avoid empty
scaffold directories, placeholders and duplicated generic instructions.

The source allowlist is intentional: review newly staged files, including nested
repositories/configuration, before committing. No model files, binaries, raw run
results, generated answers, sessions, keys or caches enter Git. Public benchmark
reports need a date, name, decision and tradeoffs; preserve private raw evidence.

Use only the declared D: output root for generated checks, and clean owned scratch
in finally. Do not alter original F: historical evidence or retry protected moves.
Check the source diff and Git whitespace, and distinguish structural validation
from native runtime, model or TPS acceptance.

For multi-model work, controller/profile preparation stays in scripts/runtime,
matched qualification in scripts/benchmarks, and public CPU fixtures in
scripts/checks. Plugin code, JS tests and credential-free provider examples live
in the separate ../strata Hey Dummy repository. Coordinate runtime API changes
with its provider example; update docs/operations/models.md here. No private
model catalog, generated tokenizer, request body or key enters Git. Do not copy
plugin source here or resume paused benchmarks during organization work.

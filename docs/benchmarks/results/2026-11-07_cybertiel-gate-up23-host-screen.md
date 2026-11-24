# CyberTiel CPU gate/up23 host-only placement screen

Date: 2026-11-07,22:21 America/Toronto.

Decision: **no upgrade accepted**. One new placement ran once, under unchanged
strict guards and the existing correctness task. Moving layer22 gate/up weights
to CPU reduced the logged GPU model buffer by288MiB, but did not resolve the
sustained shared-GPU-growth stop. No complete answer, TPS, correctness result,
matched performance gain, sustained resource qualification or Doom result exists.

## Narrow candidate

`cybertiel_model.gate_up23_benchmark_plan` validates the unmodified pinned vision
profile through the existing ubatch128 builder. It changes only the CPU tensor
override: gate/up expert tensors for layers0–22 instead of0–21. The only newly
moved tensors are `blk.22.ffn_gate_exps.weight` and `blk.22.ffn_up_exps.weight`.
All down projections remain GPU-resident. Each moved Q4_K tensor accounts for
approximately144MiB in the model buffer; weights and quantization are unchanged.

All other settings remain fixed: matched BF16 projector, custom pinned loader,
131072 context, Q8 target/draft caches, MTP3, eight threads, batch512/ubatch128,
draft-ubatch32, mmap/no-repack, thinking-enabled sampling and original task/oracle.
The candidate is private host-only port19083, not an installed profile or native
CyberTiel Low/provider acceptance.

The runner adds a mutually exclusive `--cpu-gate-up23` selector, which schedules
exactly one unpaired placement arm. It cannot be combined with a ubatch candidate.
No failed control or previous configuration was replayed. A four-case focused
native Windows CPU suite passed before execution, including an exact comparison
of the override's tensor matches and rejection of a mutated ubatch control.

The same guard options were used:8GiB startup RAM/commit admission,5GiB live stop,
4GiB hard floors,1GiB dedicated GPU reserve, immediate/sustained shared-growth
limits, paging/error/stale-telemetry checks, suspended ownership and exact Job
retirement. Callback bound180s; existing startup bound90s. No guard exceptions,
oracle edits, prompt reductions, builds, service shutdowns or TV actions occurred.

## Observed result

```text
status: stopped
reason: sustained shared GPU growth
ready_seconds: 17.312
actual prompt tokens at task admission: 8400
completed measurements: none
retired: true
telemetry_worker_retired: true
action_worker_retired: true
retirement_error: absent
```

The logged Vulkan model buffer was14,482.16MiB versus14,770.16MiB in the earlier
CPUgate/up22 control: exactly288MiB smaller. An independent comparison of actual
launch argument lists confirmed that only the tensor override changed between
those two private-port launches.

Device-wide GPU shared usage began at74,969,088bytes and peaked at225,005,568bytes,
approximately143.09MiB growth. This crossed the existing128MiB sustained limit;
the limit was not waived. Peak dedicated usage was19,618,373,632bytes against
21,458,059,264bytes total. Minimum available RAM was15.00GiB and minimum commit
headroom31.19GiB. These device-wide observations do not establish model-specific
spill or a GPU/driver fault.

This is evidence that reducing static GPU weight allocation alone did not remove
this guard blocker. Do not infer a general resource improvement or blindly
continue moving more layers without a new allocation/workspace hypothesis.

## Retained evidence and verification

Raw private root:
`D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_222137_576021_cybertiel-cpu-gate-up23-ubatch128-unpaired-host-screen\`.
It contains the manifest, source hashes, summary, actual process identity and
arguments, stdout/stderr, telemetry and guard result. Retained unique evidence:
142,337bytes, below the existing128MiB stage budget. Nothing was deleted or
rewritten from earlier screens.

Summary SHA-256:
`a923c77b479f75ab558345956b151a06c7a898801b3e8de57c30e15dcea4695b`.
It records `comparison_kind:unpaired_placement`, `matched_screen_complete:false`,
`eligible_for_promotion:false`, and `installed_files_unchanged:true`.
The owned process was PID14064, creation time1794108098.4653554; final read-only
process/port verification is recorded with the turn's command output.

Installed control SHA256 remains
`05fbc3caab6f785acec1d6432b7833847bb3df6d95d47036bd3b40f155210a3f`;
catalog remains `9a2472968c4772fdc391cf8a090718164efecfd01c409cf0aec42c71d8df487f`.
Installed Windows source, provider credentials, defaults and unrelated workloads
were not changed. The prior17 stale `../strata` documentation links remain an
unrelated repository-check failure, not an excuse to claim a clean global check.

Usage is in the [scoped benchmark runbook](../../operations/cybertiel-benchmark.md).
Do not replay this failed placement unchanged. The overall improvement objective
remains open, and native full/balanced/Doom testing still needs the previously
reported physical wake of James/Toshiba; no further wake was attempted.

# CyberTiel no-op-offload host-only screen

Date: 2026-11-07,22:35–22:38 America/Toronto.

Decision: **no upgrade accepted**. The single new candidate completed generation
within the strict resource guards, but failed the unchanged independent merge
oracle. No correct-code TPS, matched speedup, sustained resource acceptance, or
Doom improvement is established. Do not replay this exact failed configuration.

## Implemented and validated scope

`cybertiel_model.no_op_offload_benchmark_plan` first validates the pinned vision
control and derives its private-port ubatch128 plan. It adds exactly one flag,
`--no-op-offload`. CPUgate/up22, down projections on GPU, ubatch128, batch512,
eight threads,131072 context, Q8 target/draft caches, MTP3/draft-ubatch32, matched
BF16 projector, custom loader and all sampling/thinking settings remain unchanged.
It does not combine the failed ubatch or gate/up23 candidates.

The runner's `--no-op-offload` selector schedules exactly one unpaired workspace
arm. Its mutually exclusive selection group rejects combining it with another
candidate before any loading. Five focused native Windows CPU tests passed;
the no-load invocation verified the actual installed control and strict options.
Actual launch arguments were independently compared against the earlier
CPUgate/up22/ubatch128 launch: removing this one flag made the lists identical.

The original8GiB startup RAM/commit admission,5GiB live stop,4GiB hard floors,
1GiB dedicated GPU reserve,128MiB sustained shared-growth limit for0.5s,
256MiB immediate shared-growth limit, paging/error/telemetry watchdogs and exact
owned Job retirement were retained. Existing90s startup and180s callback bounds
were unchanged. No memory logger, backend override, build, profile edit, service
shutdown, TV operation or baseline replay occurred.

## Observed outcome

| Dimension | Retained measurement |
| --- | --- |
| Load readiness |21.718s |
| Actual prompt / cache reuse |8400 tokens /0 reused |
| Prefill |25.322391s,331.72 prompt t/s |
| First token |25.360s |
| Generation |4080 tokens in70.877147s,57.55 raw generated t/s |
| Request wall time |96.235s |
| MTP acceptance |2690/4170 drafts,64.51% |
| Natural stop |Yes, `finish:stop` |
| Code oracle |FAIL: merge handling at frozen case40 |
| Ordered context retrieval |PASS, all three keys |
| Guard status |Stopped because the independent output assertion failed, not a resource stop |

The merge implementation discarded a valid zero-length closed interval. The
unchanged frozen verifier rejected it. The model's code/reasoning and exact oracle
failure are retained privately; assertions and prompt contracts were not modified.
The57.55t/s rate includes reasoning and an incorrect final answer, so it is not
correct-code throughput. This one error does not prove the flag caused a quality
regression, but it prevents acceptance.

## Allocation observations and their limits

The static GPU model buffer stayed14,770.16MiB. Target Vulkan compute decreased
to59.34MiB from the earlier control's184.00MiB, while target Vulkan_Host compute
was38.40MiB rather than36.27MiB. This is consistent with changing scheduler
promotion and transfer behavior, not merely reducing the host compute-buffer size.

Adapter-wide shared usage began at71.496094MiB and peaked at172.027344MiB:
**100.53125MiB growth**, below the unchanged128MiB sustained threshold throughout
this bounded request. Minimum available RAM was11.61GiB; minimum commit headroom
29.66GiB. Peak dedicated usage was19,850,227,712bytes, with the1GiB reserve still
enforced. No resource/error guard fired.

The previous original-placement ubatch128 run stopped at143.0859375MiB growth,
but never completed a reply. This is not a completed matched control/candidate
comparison. Do not quote a speedup against the incorrect ubatch64 run or claim
sustained stability from one request. Adapter-wide PDH still does not attribute
every byte to this process or distinguish each staging allocation.

## Evidence and retirement

Private root:
`D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_223559_657566_cybertiel-cpu-gate-up22-ubatch128-no-op-offload-unpaired-host-screen\`.
It retains the manifest, source fingerprints, actual process identity/arguments,
telemetry, stdout/stderr, full answer/reasoning, correctness failure and summary.
Retained unique evidence:484,712bytes, below the128MiB stage budget. No original
or failed evidence was deleted or rewritten.

Summary SHA256:
`e42d079394006de11d415d42efee6912d8134ab09ea0f21e3b67c4bede96f922`.
It states `comparison_kind:unpaired_workspace`, `matched_screen_complete:false`,
`eligible_for_promotion:false` and `installed_files_unchanged:true`.

Backend PID17392 (creation time1794108960.581524), telemetry worker and action
worker all report retirement, with no retirement or telemetry errors. Final
native process/port verification is recorded in the turn's command output.
Installed profile SHA256 remains
`05fbc3caab6f785acec1d6432b7833847bb3df6d95d47036bd3b40f155210a3f`;
catalog remains `9a2472968c4772fdc391cf8a090718164efecfd01c409cf0aec42c71d8df487f`.
Installed Windows source, providers, credentials, defaults and unrelated work
were not changed. The pre-existing17 old `../strata` documentation links remain
a repository-check limitation.

The read-only correlation script now derives whether the selected flag has run
from retained arm receipts instead of keeping the selection-time false constant.
The earlier22:30 correlation receipt remains immutable historical evidence.

See [source-based diagnosis](2026-11-07_cybertiel-shared-growth-diagnosis.md) and
the [benchmark runbook](../../operations/cybertiel-benchmark.md). The candidate
remains unpromoted and the installed control is retained. Any further work must
retain this correctness failure, avoid unchanged replay and qualify capability,
matched performance and sustained/native behavior before claiming success.
Toshiba's previously reported physical-wake blocker for Doom is unchanged.

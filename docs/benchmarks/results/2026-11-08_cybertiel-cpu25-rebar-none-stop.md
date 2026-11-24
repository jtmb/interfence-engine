# CyberTiel CPU25/ReBAR/none-load matched screen: guard stop

Date: 2026-11-08, America/Toronto.

**Outcome: no inference and no speed result.** The first control loaded and
initialized, then stopped at the unchanged dedicated-GPU headroom guard before a
request. The owned model, action worker, and telemetry worker retired cleanly;
positions 2–4 were not attempted. No retry of this CPU25 plan is authorized by
this report.

## Candidate and fixed settings

The predeclared comparison was CPU25 mmap/host-visible-disabled control versus a
CPU25 candidate using capability-gated ReBAR and `--load-mode none`, in control /
candidate / candidate / control order. CPU25 moves only gate/up expert tensors in
layers 0–24 to CPU; down projections remain on GPU. The private runner used the
same 8,192-token code-v2 request, batch512/ubatch128, 8 threads, UD-Q4_K_XL model,
integrated MTP, context131072, Q8 target/draft caches, and the matched projector.
No image request was sent. The candidate plan and all ordinary RAM/commit,
dedicated-GPU, shared-GPU, paging, error, correctness, and retirement guards were
unchanged.

## Observed stop

The CPU25 control loaded with `mmap`; the pinned loader emitted its warning that
CPU tensor overrides with mmap may perform worse and suggests `--load-mode none`.
Its Vulkan model buffer was13,906.16MiB, down288.00MiB from the earlier CPU24
control's14,194.16MiB. Despite that real allocation reduction, peak adapter
dedicated use was20,489,879,552 of21,458,059,264 bytes, leaving968,179,712 bytes
(about0.90GiB), below the required1GiB reserve by105,562,112 bytes. The guard
stopped the process. Minimum available RAM was9,279,270,912 bytes and minimum
commit headroom was24,539,201,536 bytes; no other stop reason was reported.

Because no request ran, decode TPS, prefill TPS, correctness, and candidate-versus-
control speed are all **unavailable**. The partial ABBA is not a completed matched
comparison. No profile, model, context, quantization, cache, or capability setting
was changed.

## Evidence and next distinct candidate

Private raw evidence remains under:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_034703_956369_cybertiel-cpu25-min1024-rebar-none-abba-host-screen\`

The summary records `installed_files_unchanged:true`, the dedicated-GPU stop,
clean retirement, exact plan/source hashes, and unattempted positions. The new
candidate moves layer25 gate/up experts to CPU as well, using the measured288MiB
CPU25 buffer reduction as evidence for trying one more placement step. Its
performance remains untested; it will retain the same reserve and all other guards.

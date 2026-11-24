# Native benchmarking workspace — 2026-11-10

> Historical initial delivery. The installed
> [modular follow-up](2026-11-10-modular-benchmarks.md) removes the seven-model cap
> and model-specific summaries, adds live capability discovery and extension
> registries, and supersedes the deployment/hash/test counts below. Original
> evidence, suite provenance and limitations remain applicable.

## Delivered and current 9B result

The owner requested a benchmarking tab with attractive charts and chose **both**
performance and standardized quality suites. The installed native **Benchmarks**
tab has responsive summary cards, color-coded comparison bars, metric/suite
selectors, measured run progress, run/cancel confirmation, dataset setup and
result details/CSV/JSON copy. The actual Windows screen was captured and inspected.
An initial overflow was corrected before final delivery; numerical card/chart
positions are also tested at1320,1024 and effective682-pixel widths.

The tab reads21 actual saved Ornith pilots from four known private ledgers,
deduplicating run IDs. It does not invent production examples or rewrite/import
the raw files into new historical runs. These21 rows are an indexed subset, not a
claim to replace the complete23-pilot research record and separate diagnostics.

| Ornith1.5-9B Q8_0 observation | Native raw decode | Decision |
| --- | ---: | --- |
| Best independently correct unpaired pilot |85.4554tok/s|Not matched upgrade qualification|
| Fastest rejected complete answer |140.6967tok/s|Incorrect code; no eligible correct-code rate|
| Latest completed isolation pilot |130.7607tok/s|Incorrect code, identical CPU/GPU reasoning/output|

These are **reasoning-inclusive**, short182-token-prompt observations with
configured131072 capacity, not occupied-near128K measurements or model-capability
acceptance. Correct/repeatable120TPS remains unqualified. See the
[original screen](../benchmarks/results/2026-11-09_ornith9b-q8-speed-screen.md) and
[later isolation record](../benchmarks/results/2026-11-09_ornith9b-reduced-draft-head.md).

## Explicitly initiated suites

- **Generation performance**:1–10 natural text completions/model. Raw native
  decode/prefill, observed first emitted text/reasoning latency, cold load and
  memory; no correctness score is fabricated for this suite.
- **MMLU generated answer**:1–100 seed42-selected test questions/model,0-shot,
  greedy generation, strict final A/B/C/D match. This is **not canonical5-shot
  log-likelihood MMLU** and not a full leaderboard score.
- **GSM8K exact answer**:1–100 seeded test questions/model,0-shot greedy generation,
  strict final `#### number` match with decimal/comma normalization.

All use thinking enabled,8192 output cap,180-second request and one-hour job
bounds. Exact suite/sample count/models are frozen in a confirmation. Existing
weight/context/cache precision, profiles and defaults are unchanged. No
model-generated code is executed; HumanEval is not implemented. Up to seven
public owned native models may be compared; private speed variants/remote URLs,
shell commands and arbitrary scripts are not accepted by the API.

Charts keep suites/sample counts/protocol versions separate. Failed/incomplete/
cancelled jobs cannot acquire eligible aggregates; missing counters/timings are
unknown, not zero. Native request IDs must be fresh, and mismatched usage/native
token counts cannot qualify a rate. Raw rates remain distinct from independently
correct rates, and screening never promotes a profile/default automatically.

## Controller and lifecycle

Authenticated same-origin endpoints:

- `GET /v1/benchmarks`: suites/readiness, read-only saved summaries, active state.
- `POST /v1/benchmarks/run`: exact models/suite/samples plus explicit `confirm:true`.
- `POST /v1/benchmarks/cancel`: exact current job ID.
- `POST /v1/benchmarks/datasets`: explicit allowlisted dataset selection.

The existing FIFO controller gate is held across the entire run: one owned model,
no raw second server or interleaved user requests. Start refuses an already loaded
model, active request, transition, retirement or setup job; the user unloads their
own model first. Live benchmark telemetry uses the stricter existing benchmark
policy, with admission rechecked for each model, not interactive overrides.
Cancellation closes only the job's upstream request; finalization unloads and
verifies retirement before restoring the original **unloaded selection**. It never
silently reloads an owner model. Native benchmark loading is inline so Cancel is
not hidden behind the ordinary model-loading overlay.

Durable new runs use Toronto dates under
`D:\Codex\strata\benchmarks\YYYY-MM-DD\<timestamp>_app-benchmark-<id>`.
Plans/profile hashes, raw prompt/response JSONL, terminal summaries and bounded
telemetry/abort evidence remain private. Reads do not load, extend idle time,
download, recursively crawl raw benchmark trees or resume an interrupted run.
Interrupted/unretired receipts cannot become accepted chart aggregates.

## Dataset provenance and setup

Setup is a separate confirmed action; neither dataset nor parser was downloaded
for this implementation. Files remain under`D:\Codex\strata\benchmark-data`.

- [MMLU official dataset](https://huggingface.co/datasets/cais/mmlu/tree/c30699e8356da336a370243923dbaf21066bb9fe/all),
  MIT, revision`c30699e8356da336a370243923dbaf21066bb9fe`;
 3,504,718-byte test Parquet,14042 rows, SHA256
 `74a41822ce7d3def56e1682f958469c04642a5336a5ce912fa375fdb90fb25d7`.
- [GSM8K original](https://github.com/openai/grade-school-math/tree/3101c7d5072418e28b9008a6636bde82a006892c),
  MIT,749,738-byte test JSONL,1319 rows. Immutable Git blob
 `e4c2ff4942b9a78bd74f04141224c11e28d12dc9` is verified over the full Git blob
 framing; a full SHA256 is then recorded in the installed manifest.
- [Official PyArrow21.0.0](https://pypi.org/project/pyarrow/21.0.0/), Apache2.0,
  Windows x64/CPython3.12 wheel26,203,175 bytes; SHA256
 `cf56ec8b0a5c8c9d7021d6fd754e688104f9ebebf1bf4449613c9531f5346a18`.

Pinned HTTPS sources/lengths/digests are checked; no remote dataset scripts, pip
resolver or shell execution. Archive paths/count/size are bounded. The parser
uses isolated Python without provider credentials, is attached suspended to the
controller's existing OS owner before resumption, and is bounded/retired. Dataset
setup blocks controller retirement while active. Failed setup scratch is retained
at unique paths, allowing a later explicit retry without overwriting its evidence.
Readiness requires the normalized-row manifest/hash; changed data is not trusted.

## Build, verification and limits

Original19-file deployment (superseded by the modular follow-up):
`D:\Codex\strata\runtime\app-benchmarks-2026-11-10`.
Added`benchmark_service.py`/`benchmark_datasets.py`; changed controller/routing.
The controller was idle/unloaded before reversible activation; original descriptors,
app, catalog/default, seven profiles, preferences, guard settings, ledgers and
other admission fences were preserved. Error HTTP replies now close connections
when unread rejected body bytes could otherwise become a spurious next request.

- **207 CPU tests passed; one deliberate live-ownership skip (208 scheduled)**.
- **17 Rust tests passed**, release/locked/offline, no final build warnings.
- Repository checks: **111 Python files,20 skills,22 PowerShell files**.
- CPU fakes cover scoring, unsafe/invalid admission, gate exclusivity, cancellation,
  retirement/selection restoration, missing/mismatched counters, partial SSE
  evidence, dataset integrity, hostile redirects and HTTP auth/origin boundaries.
- The actual native window and authenticated read-only API show21 real rows,
  no active job and no downloads/inference. UI tests cover minimum/zoom layout,
  immutable confirmation, missing metrics and failed-rate colors.

**Not exercised:** real model benchmarking, real dataset download/conversion,
engine cancellation, full standardized suites or hardware-level acceptance.
Those require a subsequent explicit confirmed user run. This delivery does not
resume Ornith optimization, replay spent failures, remove assets or claim quality/
speed improvement. No commits, pushes, publication or CI execution.

Final native app SHA256:
`c97f560b69e6c8a97ddf5e94a70c7c7d76fef69517d85c62839018ee84be83b5`.
Previous app SHA256:
`f076be27527f9d1a331b66ff529803e138e125413c1ffc2afb239d42753edbe4`.
Receipts, rollback, tests and both original/final native captures:
`D:\Codex\strata\model-setup\2026-11-10-benchmark-workspace-v1`.

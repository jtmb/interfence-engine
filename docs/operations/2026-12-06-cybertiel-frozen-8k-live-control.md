# CyberTiel frozen 8K live control and same-engine second request (2026-12-06)

Status: **live evidence recorded; no speed acceptance and no promotion.** This is
the control arm the open board cards were missing: a real, fresh CyberTiel load
that answers the frozen 8K request on the currently installed fast profile, and a
second request on the same engine.

## Why this run exists

Every remaining acceptance criterion on the open 2026-12-06 cards needed a live
CyberTiel load: the cold-boundary question (`mxbfry0w-12-tp8e6m`), a fresh 8K
baseline for the host-RAM comparison (`mxbfry12-18-oyjyur`), and a live baseline
for the fast-recipe fallback and the physical-RAM pacing gate
(`mxbh6c50-1y-zrep6z`, `mxbfrpz1-6-7xn6p2`). The last recorded owner response in
that workstream authorised four bounded *synthetic* GPU checks and explicitly not
a model load, so none of it ran.

On 2026-12-06 the owner was asked in this session and answered **"Yes - load and
qualify now"**, and separately answered that the preserved
`qwen-managed-admission.json` record must stay untouched. Both answers are
honoured here.

## Entry state, measured

| Check | Result |
| --- | --- |
| Listeners at session entry | none on 8082 / 8083 / 19082 |
| Controller during both loads | shared controller PID 9704 listening on 8082, idle and unloaded between loads |
| `llama-server` / `strata-q4-lite` / `strata.exe` processes | none before and after each load |
| Available physical RAM | 21.30 GiB of 31.93 GiB |
| GPU | AMD Radeon RX 7900 XT, driver 32.0.32029.2010 |
| Preserved `qwen-managed-admission.json` | unchanged, sha256 `d8e55280e114a4c2febcfef2862106dc231f6be9802d5becb592c21af9fbe158`, report `0a78df59…`, mtime 2026-11-01 |
| Installed native bundle | `mtp-cold-boundary-v1`, manifest `b8dc8bc3…`, adapter `vulkan-host-commit-admission-v1`, one changed member (`ggml-vulkan.dll`) |

The controller was started from `scripts/runtime/strata-latest.ps1` after that
entry check, unloaded before run 1, and stopped and retired at the end of the
session, leaving no listener. Run 1's engine record names the controller as its
parent (`engine_owner.parent` = PID 9704).

The bundle manifest records `host_commit_admission` only. This is the separate
mapped recipe's installed bundle, not evidence of the DLLs loaded in this run.
Run 1's engine owner instead identifies the fast recipe's executable under
`model-console/expert-stream-pageable-build/runtime`; Run 2 reports the same
managed profile. Neither run used or qualified the rebuilt candidate.

## Installed profile actually loaded

Catalog id `cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp`, profile
`cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-v1.json`, pin
`cf01631f246b036192bc5be6af8817685d9ed783d40da3cbb5253c3f95b21ad3` (read back and
matched). This is the fast **unmapped** recipe the catalog was switched to
earlier today: `--load-mode none`, `--no-repack`, 16 CPU gate/up expert blocks,
131072 context, Q8 target and draft KV, MTP depth 3, threads 10, image min tokens
1024, no mmproj offload.

It is a **different load path and a different profile pin** from the failed
2026-12-06 00:58 position, which ran the adaptive *mapped* profile (`d4f491e3…`).
This is not a replay of that position.

## Run 1 - project harness, one fresh load

Command (absolute output path is required by the harness):

```powershell
python -B scripts/benchmarks/current_condition_coding.py `
  --model cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp `
  --output <repo>\artifacts\benchmarks\2026-12-06_092728_live-cold-boundary-control `
  --reference-inputs <repo>\artifacts\benchmarks\2026-12-06_005803_sustained-70tps\p1\frozen-inputs.json `
  --run
```

The controller was idle and unloaded first (`strata-latest.ps1 -Action Unload`,
exit 0). The harness verified the frozen request bytes
(`frozen_reference_matched: true`), the profile pin, the guard settings and the
protected files, and retired the engine afterwards.
The frozen request disabled prompt caching (`cache_prompt: false`).

| Field | Value |
| --- | --- |
| Exit status | 1 (`RuntimeError: Non-natural completion; no next position`) |
| Load wall | 22.406 s |
| Request wall | 138.156 s |
| TTFT | 16.281 s |
| Prompt tokens | 8,538 (frozen templated count, `cache_n = 0`) |
| Prefill | **544.625 tok/s** |
| Decode | **67.205 tok/s** (`predicted_n` 8,192 over 121.881 s) |
| MTP draft | 8,022 drafted, 5,516 accepted (68.8 %) |
| Finish | `length` at the 8,192 cap |
| Output | 28,813 chars of reasoning, **0 chars of code** |
| Retirement | `retired: true`, `exact_engine_retired: true` |
| Guards / protected files | unchanged (`guard_settings_unchanged`, `protected_files_unchanged`) |
| Host extrema during the run | min available RAM 8.21 GiB, min commit headroom 15.49 GiB, peak GPU dedicated 19.24 GiB |

Evidence: `artifacts/benchmarks/2026-12-06_092728_live-cold-boundary-control/`
(`declaration.json`, `frozen-inputs.json`, `position-1.json`, `result.json`),
console log `artifacts/checks/2026-12-06-live-cold-boundary-control.log`.

### Against the 2026-12-06 00:58 mapped position

| | Mapped adaptive (`d4f491e3…`) | Fast unmapped (`cf01631f…`) | Ratio |
| --- | ---: | ---: | ---: |
| Decode tok/s | 48.103 | **67.205** | 1.40× |
| Prefill tok/s | 258.199 | **544.625** | 2.11× |
| Output at cap | 8,192 | 8,192 | - |
| Reasoning chars | 28,813 | 28,813 | identical |
| Code | none | none | identical |

Both 8K observations stopped at the cap without code. The rates use the engine's
timing fields; the earlier sustained-attempt record's 48.109 uses its separate
pooled formula. These runs do not isolate the cause of the rate difference.

1. On the real frozen 8K prompt the fast unmapped recipe decodes **1.40× faster**
   and prefills **2.11× faster** than the adaptive mapped profile measured earlier
   today. This is a single pair on one machine, not a pooled rate and not a
   promotion.
2. The same 8,192-token `length` stop and 28,813-character reasoning length
   occurred on both paths. Mapped loading was not necessary for that outcome.

## Run 2 - same-engine second request (the cold-boundary question)

The harness stops at the first non-natural completion, so the same two frozen
requests were sent back to back on **one** engine by a one-use runner that was
removed during cleanup. It posted only to the controller's own `/v1/load`,
`/v1/chat/completions` and `/v1/unload`, added no runtime option and changed no
guard, and it refused to start unless both frozen bodies reproduced their pinned
SHA-256 values. It is not re-runnable byte-identically; the recorded output in
`record.json` is the evidence.

Both frozen bodies set `cache_prompt: false`, so `cache_n = 0` is forced by the
request rather than observed. The pair therefore performs two full prefills and
says nothing about prefix carry-over; what it can show is whether a second,
longer request on the same engine completes normally.

| Field | Request 1 (frozen 8K) | Request 2 (frozen 12K) |
| --- | ---: | ---: |
| Prompt tokens | 8,538 | 12,392 |
| Reused prefix (`cache_n`) | 0 | 0 |
| Prefill tok/s | 521.436 | 531.177 |
| Decode tok/s | 66.247 | **69.441** |
| Output tokens | 8,192 | 3,205 |
| Finish | `length` (cap) | **`stop`** |
| Reasoning chars | 28,813 | 9,714 |
| Code chars | 0 | 1,570 buffered / 1,557 body (fences excluded) |
| MTP draft / accepted | 8,022 / 5,516 | 3,204 / 2,136 |
| TTFT | 19.468 s | 23.468 s |
| Request wall | 143.125 s | 69.609 s |

Load wall 20.984 s. Available RAM: 24.21 GB before load, 17.39 GB loaded,
14.37 GB after request 1, 14.59 GB after request 2, 22.05 GB after unload.

Correctness of request 2, checked independently of the model:

- `python -B scripts/benchmarks/verifiers/verify_intervals_v2.py
  artifacts/checks/2026-12-06-run2-generated-intervals.py` → exit 0,
  `{"passed": true, "randomized_cases": 600, "large_endpoint_check": true}`.
- The three frozen context keys were recalled in order:
  `a14bb7d6ef22140d`, `20a028ec67f21000`, `67e6f6e008ace44d`.

Retirement: `/v1/unload` returned 200, health `loaded: false`, guard state
`unloaded`, `retired: true`, guard settings revision `9f5ab0cc…` unchanged before
and after.

Adaptive residency acted on its own during the run: the guard entered
`waiting_for_headroom` on `low_dedicated_gpu_headroom` at admission, adapted the
live GPU request target twice (414,879,232 → 156,802,560 bytes), and never
changed weights, context, KV precision, placement, threads or sampling. Its own
capability readback still reports `live_gpu_layer_resize: false`.

### What this answers

- **No cross-request failure was observed, in one pair.** A 12K request sent
  immediately after a capped 8K request on the same engine completed naturally,
  produced code that passes the independent oracle, and did not stall, corrupt or
  repeat the request identity. This is a single observation on the installed
  admission-only bundle; it is not a boundary measurement, and it does not show
  what the inactive cold-boundary path would have changed.
- **The 8K cap is not a load-mode effect.** The same 8,538-token prompt stopped at
  the same 8,192-token `length` with the same 28,813-character reasoning trace on
  both load modes. The 12K request on the same engine reasoned for only 9,714
  characters and stopped by itself, so verbosity belongs to the prompt rather than
  to the load path; whether a boundary fault contributes is not tested here.
- **69.441 tok/s decode with a natural stop and correct code** is the best such
  observation on the installed llama.cpp recipe today. It is one position, not a
  pooled rate, and it is below the 70.0 tok/s line the earlier predeclaration
  would use for any sustained claim.
- The generation itself was imperfect and is recorded as such: it emitted a
  markdown fence although the prompt asked for none, and it produced a single
  `CONTEXT_KEYS` table rather than three `CONTEXT_KEY_1..3` constants. The three
  key values were still recalled in order, and the interval code is correct.
- Evidence: `artifacts/benchmarks/2026-12-06_094500_second-request-cold-boundary-diagnostic/record.json`,
  console `artifacts/checks/2026-12-06-second-request-diagnostic.log`,
  generated code `artifacts/checks/2026-12-06-run2-generated-intervals.py`.

## Limits

- One machine, one GPU, three requests. No spread, no repeat, no matched pair.
- The frozen requests carry `max_tokens: 8192`, so the 8K request stops at the cap
  with reasoning and no code on both load modes. That request is not a valid
  benchmark position; the harness is right to refuse it.
- The cold-boundary fix cannot be qualified live here: the installed bundle has
  the admission-only adapter, and installing the rebuilt candidate needs explicit
  owner authority that has not been given for unqualified native bytes.
- The four synthetic GPU fixture positions remain unrun. The owner's earlier
  authorisation for them stands, so authority is not what is missing; what is
  missing is a verified idle boundary and a quiet workstream. At the time they
  were attempted, the fixture's idle gate refused on the mere existence of the
  preserved admission record; while this session was running, a concurrent
  session replaced that with a liveness test (positively retired record plus a
  gone recorded process no longer blocks) and began its own work on the pacing
  gate, so the positions are left to that workstream rather than duplicated here.
  The owner separately decided the record itself stays preserved. The controller
  this session started held port 8082 until it was stopped at the end, and the
  fixture's idle gate refuses while any protected port listens.
- Run 2's runner was one-use scratch and has been removed, so that step is not
  re-runnable byte-identically; its raw output is preserved in `record.json` and
  the extracted generated code is kept under `artifacts/checks/`. Evidence logs
  from `strata-latest.ps1` are UTF-16, which some text tools read as binary.

## Decision recorded for the cold-boundary card

The card's live criterion was "a matched fresh-load comparison showing the
cold-boundary path active". On the installed arm the path is inactive by
construction, and the candidate arm cannot be installed: the offline candidate
manifest is explicitly `UNQUALIFIED_NOT_INSTALLED`, and installing a native
runtime library is an activation, which the repository's check rules require to
have its own authority. That authority has not been given for unqualified bytes,
and a refused or unproven target is never pushed through by another route.

**Keep candidate qualification open.** Lack of runtime authority does not show
that the source or fix is unrecoverable. The source revision is identified and pinned
(`abb76ab380c7f3f731e365a859fb4cc64e939bb8`, SDK 1.4.357.0, all 1,575 named
shader modules matched), the rebuilt bundle hashes are recorded
(`f3af25cd…`, `ggml-vulkan.dll` `b8badfcd…`, `llama-common.dll` `72e093f6…`),
and the last piece - live qualification of the candidate - would need an owner
decision to install unqualified bytes. That decision is not requested here. The
installed admission-only bundle stays unchanged and nothing was installed.

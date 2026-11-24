# CyberTiel current-condition functional test — 2026-11-14

## Outcome

The installed `cpu16-u256-mtp3-t10-cache-v1` profile loaded and answered two
independently checked requests with the owner's existing applications running.
ChatGPT remained open throughout. This is a functional smoke test, not sustained
performance, OpenCode tool-use, or low-RAM stress qualification.

**The full RAM-adaptation requirement is not established.** The controller
adapted GPU request admission, but this profile does not declare the existing
file-backed allocation/physical-residency capabilities. No runtime, profile,
guard-setting, driver, power, pagefile, application or goal changes were made.
The initially stopped controller was started unloaded through its owned launcher.

## Observed results

Load endpoint wall time: **28.969 seconds**; native-health progress reached ready
at 26.531 seconds. Configured context remained 131072, with unchanged UD-Q4_K_XL
weights, Q8 target/draft KV, MTP3 and CPU BF16 vision placement.

The synthetic request contained repeated reference code followed by twelve
integer-sum rows. Expected results were calculated independently in the client;
both complete JSON answers matched all twelve rows and stopped naturally.
No generated code was executed.

| Metric | First request | Identical repeat |
| --- | ---: | ---: |
| Actual prompt tokens | 5299 | 5299 |
| Cached tokens | 0 | 5295 |
| Newly evaluated prompt tokens | 5299 | 4 |
| Output tokens, including reasoning | 355 | 373 |
| HTTP wall time | 30.531 s | 9.125 s |
| Native prompt evaluation time | 21.408946 s | 0.111644 s |
| Native decode | 38.94959 tok/s | 41.36399 tok/s |
| Correctness | 12/12 | 12/12 |

Prompt evaluation time is not measured client streaming TTFT. These short,
different-workload observations do not reproduce or disprove the earlier
73.57 tok/s observation, isolate a performance cause, or qualify 70–75 tok/s.

## Resource and adaptation evidence

- Before testing, Windows reported roughly 10–11 GiB available physical RAM.
- Guard minimum available RAM: **3,270,369,280 bytes** (3.046 GiB).
- Guard minimum commit headroom: **7,952,560,128 bytes** (7.406 GiB).
- Adapter-wide peak dedicated/shared GPU usage: 21,177,044,992 / 1,471,508,480
  bytes. These are not model-attributed allocations.
- Interactive residency feedback learned one healthy shared-memory plateau and
  adjusted the live GPU request target once, to 222,989,824 bytes. It explicitly
  retained the configured 1 GiB load-admission reserve and existing emergency
  settings. This is the existing interactive policy, not a strict benchmark pass.
- Runtime allocation feedback explicitly reported **saved profile**, with no
  reviewed automatic allocation adapter. The saved allocation mode is `none`.
- `managed_candidate_plan()` in `scripts/runtime/cybertiel_model.py` declares
  file-backed and working-set capabilities only for `MANAGED_FAST`,
  `MANAGED_FALLBACK` and `MANAGED_CACHE`, not the newly installed `MANAGED_FASTEST`.
  Consequently this load did not enable proactive physical working-set control.
- No artificial memory pressure was introduced. Survival at lower RAM or over a
  long-running job remains untested; GPU request adaptation is not proof of RAM
  adaptation or hot layer/context resizing.

## Retirement and preservation

The test-owned model was unloaded through the authenticated shared controller
only after both requests completed and it was idle. The guard recorded
`bounded_inference_completed`, `retired: true`, and no violation or retirement
error. A subsequent MCP snapshot confirmed connected, idle and unloaded.

At 05:08:53 UTC, Windows reported **12,136,607,744 bytes** (11.303 GiB) available
RAM, 18 ChatGPT processes, the original ChatGPT parent still alive, and no private
19082 listener. All user applications were left untouched. No cleanup files were
deleted; the 502,559-byte native run directory is retained as the unique resource
and retirement witness for this test.

The catalog/profile was unchanged. Profile SHA-256:
`cf01631f246b036192bc5be6af8817685d9ed783d40da3cbb5253c3f95b21ad3`.

Native guard report (local-only):
`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\2026-11-14_000548_248542_managed-cybertiel-UD-Q4_K_XL\result.json`.

Report SHA-256:
`10af1133075a85d09f67b72e38e5373c8096d18ebeebf52b66eda2cb0e68edb0`.

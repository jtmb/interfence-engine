# CyberTiel throughput attribution — 2026-12-06

**Cannot attribute with current evidence.** The adaptive mapped profile measured
43–48 tokens/s on the recorded long requests; the historical unmapped 73.57
tokens/s came from a different request. The December unmapped probes reached
57–61 tokens/s on shorter replies, but none of these results isolate the cost of
mapping, the driver or native engine bundle, or host memory pressure. No new
runtime comparison was run, and nothing was promoted.

## Measured positions

Prefill is reading the prompt; decode is generating tokens, including any
reasoning. TTFT is time to first token. Rates are observations, not an eligible
pooled comparison.

| Run and request position | Prompt / output tokens | Finish and correctness | Load / TTFT / request wall (s) | Prefill / decode (tokens/s) |
| --- | ---: | --- | --- | ---: |
| Nov 13 unmapped, cold coding | 8,070 / 412 | Thinking on; finish and independent check not reported for this row | — / 12.795 / — | 630.7 / 73.57 |
| Nov 14 mapped V5, frozen 8K first | 8,538 / 5,936 | Natural stop; independent code and retrieval pass | 38.844 / — / 173.969 | 237.284 / 43.023 |
| Nov 14 mapped V5, frozen 12K second, same engine | 12,392 / 5,249 | Natural stop; independent code and retrieval pass | same load / — / 156.578 | 260.656 / 48.225 |
| Dec 6 mapped, P1 frozen 8K | 8,538 / 8,192 | **Invalid:** stopped at the cap, reasoning only, no code; checker did not run | 34.985 / 33.109 / 203.390 | 258.199 / 48.109 |
| Dec 6 mapped, P1 12K and P2–P4 | — | Not sent under the declared stop rule | — | — |
| Dec 6 unmapped, short interval probe | 2,508 / 41 | Natural stop; correct example, no independent checker | 24.95 / 8.985 / 9.656 | 279.92 / 60.726 |
| Dec 6 unmapped, code probe | 223 / 1,082 | Thinking off; finish not recorded in the write-up, no independent checker; raw row not retained | — / 2.64 / 21.58 | 89.09 / 57.14 |

The invalid Dec 6 P1 rate is 8,192 tokens over 170.28046 decode seconds; the
engine printed 48.10299. Draft-token acceptance was 5,516 of 8,022 on P1 versus
29 of 33 and 761 of 960 on the two unmapped probes. This is extra evidence
that the requests did different work, not a measurement of why they differed.
The [Nov 8 host screen](../benchmarks/results/2026-11-08_cybertiel-70tps-cpuvision-win.md)
has its own four matched positions and a 74.030 pooled candidate result. It used
CPU vision, an internal batch size of 512 and a two-token draft limit. It was
never installed and is not the 73.57 observation.

## What matches, and what does not

- **Inputs and completion:** Both mapped 8K records refer to the frozen request
  and report 8,538 prompt tokens. The December receipt has a request fingerprint,
  but the November sanitized summary does not print one to compare byte for byte.
  Both used the 8,192-token cap with thinking on; one finished correctly and the
  other produced no answer. The unmapped rows do not match those inputs, output
  lengths, or verified completion. An 8K label is not proof of identical input.
- **Load path, driver and bundle:** The Nov 13 and Dec 6 unmapped records name the
  same profile fingerprint (`cf01631f…`), not the same measured environment.
  Nov 13 records AMD driver `32.0.31019.2002`; the Dec 6 write-up records a
  Nov 17 driver update, but the compared rows do not supply a complete per-run
  driver and loaded-library fingerprint. The mapped records share file-backed
  loading (`mmap`) and controls that can limit the working set (RAM currently in
  use by the process). Nov 14 V5 used profile `00649a59…` and bundle
  `f86e328d…`, with the cold-boundary draft-state reset. Dec 6 P1 used profile
  `d4f491e3…` and bundle `b8dc8bc3…`, which changes the allocation check and
  leaves that reset inactive. The reset was demonstrated on a sequential
  request failure, not as the cause of December's first-request truncation or
  of a throughput change.
- **Guards and pressure:** Nov 14 V5 kept its saved guards and protected files
  unchanged and retired cleanly. It verified 12 working-set adjustments,
   lowered the working-set limit to 4.95 GB during inference, ended at 8.19 GB
   measured working set, and restored OS limits.
  Dec 6 P1 verified unchanged 200 MB RAM and commit admission/stop guards, with
  paging checks on and clean retirement. It started the measured run with
  12.53 GiB of RAM available, reached minima of 3.97 GB available RAM and
  14.57 GB commit headroom (room for more promised memory), and peaked at
  20.138 GB dedicated and 3.503 GB shared GPU memory. It made two adjustments
  (1 GiB startup bound and restore) and ended at 8.32 GB working set. The unmapped
  probes loaded at 20.04 GiB free; the write-up reports 26.81 GiB private memory,
  10.09 GiB resident and 9.7 GiB host RAM available after load. These are snapshots,
  not equivalent pressure traces. The records do not establish identical saved
  guard revisions, matched per-phase RAM/commit/GPU headroom or comparable
  background load across all rows. Passing guards is not evidence of equal pressure.
- **Page counters:** The 1,477,825 decode faults were from a **separate** Nov 14
  mapped 8K diagnostic (50.294 decode / 301.406 prefill tokens/s), not the V5
  positions or Dec 6 P1. It logged 2,527,216 prefill faults in 28.375 s and
  1,477,825 decode faults in 118.016 s. Sampled CPU weight pages in RAM went from
  256/4,096 before the request to 4,060 at first token and 4,094 at finish. The
  startup cap was restored 1.313 s into the request. These are total process
  faults, including faults resolved from RAM; zero process read bytes does not
  rule out disk-backed faults on mapped pages. There are no matched per-phase
  fault counts, no counts tracing disk reads to the weight file, and no matched
  physical GPU-page migration counters in the compared records. The engine's
  warning about CPU weights under `mmap` identifies a plausible cost, not its size.
  In a separate same-binary sampler-backup test on the mapped path, faults fell
  from 1,475,917 to 9,647 (99.34%) while decode improved only from 50.227 to
  50.642 tokens/s (+0.826%, below the test's threshold). Total faults are not a
  reliable stand-in for lost throughput.

## Tradeoff and decision

Mapped loading demonstrated that the engine can shrink and restore its RAM
working set under observed pressure. That does not establish a lower private
commit charge, GPU-page recovery, or reliable loading in all conditions.
Unmapped loading avoids file-backed weights by making a private copy; it loaded
at the recorded headroom and had higher observed decode on the probes, but did
not show equivalent pressure recovery or matched throughput. Do not quote
73.57 as a current rate, turn the observed rate differences into a mapping
penalty, or promote either result.

Estimating the load-path effect would require separately authorized, fresh paired
runs with the same driver, loaded binaries, frozen input and sampling, natural
completion and independent correctness, unchanged guards and comparable pressure.
Record each position's timing, draft acceptance, working-set and headroom trace,
and process faults split by source where observable. This would test the load
path, not independently measure a driver or bundle effect. It does not reopen
closed driver, power or draft-off experiments or authorize replaying the failed
position unchanged.

### Evidence

- [Nov 13 installed unmapped observation](2026-11-13-70tps-driver-recovery.md)
- [Nov 14 adaptive RAM record](2026-11-14-adaptive-ram-live.md) and
  [sanitized results](../benchmarks/results/2026-11-14_adaptive-ram-live.summary.json)
- [Dec 5 rebuilt bundle](2026-12-05-cybertiel-native-allocation-d.md),
  [Dec 6 sustained attempt](2026-12-06-sustained-70tps-attempt.md), and
  [Dec 6 unmapped probes](2026-12-06-fast-recipe-selected.md)
- [Benchmark acceptance rules](../benchmarks/protocol.md)

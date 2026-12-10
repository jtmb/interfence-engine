---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"adaptive-mapped-profile-throughput","title":"Unmapped CyberTiel decodes 1.40x the mapped profile on the frozen 8K request","tags":["cybertiel","residency","performance","benchmark","load-mode"],"kind":"observation","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-06-cybertiel-frozen-8k-live-control.md","docs/operations/2026-12-06-cybertiel-throughput-attribution.md"]}
---

A same-machine comparison now exists on the identical frozen 8K request. It is one
pair, not a spread, and nothing was promoted.

| Load path | Profile pin | Decode tok/s | Prefill tok/s | Output | Reasoning chars |
| --- | --- | ---: | ---: | ---: | ---: |
| adaptive mapped | `d4f491e3…` | 48.103 | 258.199 | 8,192 (cap) | 28,813 |
| fast unmapped (`--load-mode none`) | `cf01631f…` | 67.205 | 544.625 | 8,192 (cap) | 28,813 |

The unmapped path measured 1.40x decode and 2.11x prefill. Both positions are
invalid benchmark positions - each stops at the 8,192-token cap with reasoning and
no code - so this is a timing pair, not an accepted rate. The identical
28,813-character reasoning trace on both shows the cap is not a load-mode effect.
It does not show anything about cross-request boundaries: that claim would need a
matched pair, and the one same-engine 8K-then-12K observation compares two
different prompts.

The natural stop exists on the same engine: on a second fresh load, the frozen 12K
request sent immediately after the capped 8K request finished by itself in 3,205
tokens with code that passes the independent 600-case oracle, at 69.441 tok/s
decode and 531.177 prefill. Both frozen bodies set `cache_prompt: false`, so the
zero reused prefix is forced by the request rather than observed. That is one
position and below the 70.0 tok/s line an earlier predeclaration would require for
any sustained claim.

Earlier observations stay as they were:

- **Nov 14 mapped V5:** 43.023 tokens/s on the frozen 8K request (5,936 output
  tokens) and 48.225 on the following 12K request (5,249 output tokens). Both
  ended naturally and passed independent checks.
- **Dec 6 unmapped short probes:** 60.726 tokens/s on a 41-token reply and 57.14
  on a 1,082-token reply, neither independently checked.
- **Historical, not current:** 73.57 tokens/s was a Nov 13 unmapped coding
  observation on a different request, before the Nov 17 driver update. The
  separate 74.03 tokens/s Nov 8 host screen used a different recipe and was
  never installed.

The 1,477,825 decode page faults were total process faults from a separate Nov 14
mapped diagnostic at 50.294 tokens/s. Those counts include faults resolved in RAM.
The engine warning about file-backed CPU weights points to a possible cost, not a
measured penalty.

Mapped loading demonstrated shrinking and restoring the engine's RAM working set
under observed pressure. Unmapped loading made a private copy and loaded at the
recorded headroom, but did not demonstrate equivalent pressure recovery. Do not
turn the rate gap into a promotion, quote the historical rates as current, or claim
sustained 70-75 tok/s from the 69.441 position.

Guards, protected files and retirement were verified unchanged in both Dec 6
loads, and the guard adapted its GPU request target twice on its own without
changing weights, context, KV precision, placement, threads or sampling.

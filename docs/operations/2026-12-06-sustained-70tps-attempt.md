# Sustained 70-75 tok/s attempt - 2026-12-06

Run directory `2026-12-06_005803_sustained-70tps` (predeclaration timestamp).

## Outcome

**The sustained 70-75 tok/s claim is NOT MET for this attempt.** The first
predeclared position sent the frozen 8K request only; it generated 8,192 tokens,
reached the 8,192-token cap, stopped with `finish = length`, and produced **no
code** (the reasoning field is 28,813 characters in `position-1.json`). The
independent 600-case oracle therefore never ran, because the harness refuses a
non-natural completion before scoring. Per the predeclaration, the 12K request and
positions P2-P4 were not sent, so **no 12K row exists** for this run.

Measured on that position: **48.109 tok/s decode** and **258.199 tok/s prefill**.
The decode figure is `8,192 / 170.28046 s`, the predeclared pooled definition; the
engine's own `predicted_per_second` field reads **48.10299**, the same rate on a
slightly different basis. TTFT 33.109 s, request wall 203.390 s, MTP draft
acceptance 5,516/8,022 (68.8 %), load wall 34.985 s. Guards, protected hashes and
retirement all passed.

## What is actually comparable, and what is not

The historical figures come from different recipes and different profile pins:

| Date | Recipe | Decode | Prefill | Output | Natural stop |
| --- | --- | ---: | ---: | ---: | --- |
| 2026-11-08 | CPU16/**MTP2**/CPU-vision/**u512** host screen, never installed | 74.03 | 775.2 | 5,215 | yes |
| 2026-11-13 | installed `cpu16-u256-mtp3-t10-cache-v1`, effective load mode `none` | 73.57 | 630.7 | 412 | not recorded |
| 2026-11-14 | adaptive mapped identity, V5 pin `00649a59…`, cold-boundary adapter | 43.02 / 48.22 | 237.3 / 260.7 | 5,936 / 5,249 | yes, both |
| 2026-12-06 | adaptive mapped identity, pin `d4f491e3…`, admission-only adapter | **48.11** | **258.2** | 8,192 (cap) | **no** |

Two corrections to the obvious reading:

- 74.03 belongs to the 2026-11-08 CPU-vision/u512 **host screen**, not to the
  installed unmapped recipe. It was never promoted.
- 73.57 used a prompt of 8,070 tokens and its source record does not state a finish
  reason; only its speed and output count are comparable.

The 2026-11-14 row and today's row are **not the same file**. The pins differ
(`00649a59…` then, `d4f491e3…` today; an intermediate installation was
`06e83399…`), and the native bundle differs too: 11-14 ran the cold-boundary
adapter (`f86e328d…`), today runs the admission-only adapter (`b8dc8bc3…`) with
the cold-boundary MTP fix inactive. So this is not a one-variable comparison.

What the two runs do share is the **adaptive mapped load path** (file-backed
`mmap` weights plus the working-set adapter). Their decode rates also agree: 43.0
and 48.2 on 11-14, 48.1 today. That is consistency across two runs, not proof of
cause; attribution stays open on the board (`mxbfrpz9-u-fqfl57`).

## What the record actually measured

The native engine log for today's load carries this warning (path below):

```
tensor overrides to CPU are used with mmap enabled - consider using --load-mode none for better performance
```

Source: `D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\2026-12-06_005826_871767_managed-cybertiel-UD-Q4_K_XL\stderr.log`.
The 2026-11-14 record states the same thing in its own words: the native log
"warns CPU overrides with mapped loading may be slower than `none`".

The 2026-11-14 diagnosis counted the cost on the frozen 8K request: prefill
2,527,216 page faults over 28.4 s with 170.078 CPU-seconds (~6 cores); **decode
1,477,825 faults over 118.016 s with 1,129.641 CPU-seconds (~9.57 cores total),
of which sustained system-mode CPU was about 2.3 cores**. The startup working-set
cap was restored 1.3 s after the request began, so the cap was not squeezing
decode. The same record says the process read-byte delta was zero, which it
explicitly states does **not** independently exclude mapped hard faults, so the
fault provenance is not established and no soft-versus-hard conclusion is made
here.

Cap exhaustion is not new either: two 2026-11-14 attempts (native admission v3
and original shaders v4) recorded the 12K request ending `length/incomplete` at
8,192 tokens. Today the 8K request did.

## Conditions actually observed

- At predeclaration: 17.0 GiB RAM available. At the harness before-sample:
  **12.53 GiB** (`free_ram_bytes` 13,458,173,952). The 23 GiB protocol preflight
  for near-128K runs was not met and is not claimed.
- During the run: minimum available RAM 3.97 GB, minimum commit headroom 14.57 GB,
  peak GPU 20.138 GB dedicated / 3.503 GB shared.
- Adaptive residency acted: 2 verified adjustments (1 GiB bound before resume,
  restore after); final observed working set 8.32 GB; adapter back to `os_default`.
- Guards: 200 MB RAM/commit admission and stop, paging guard on, revision
  `9f5ab0cc…`, read before and after, unchanged.
- Retirement: clean, exact engine retired, protected files unchanged.

## Positions

| Position | Requests sent | Result |
| --- | --- | --- |
| P1 | frozen 8K only | **invalid**: cap reached, no code, 48.109 tok/s |
| P1 12K | not sent | the 8K failure stopped the invocation |
| P2-P4 | not sent | per the predeclaration fail rule |

Predeclaration: `artifacts/benchmarks/2026-12-06_005803_sustained-70tps/predeclaration.md`
(written before any request). Evidence:
`artifacts/benchmarks/2026-12-06_005803_sustained-70tps/p1/` (`declaration.json`,
`frozen-inputs.json`, `position-1.json`, `result.json`).

## Decision and follow-up

Do not present 48.109 as an accepted aggregate, do not reuse this position
unchanged, and do not promote anything. Follow-up is tracked on the board:

- Epic `mxbfrcql-4-bp6yfh` - adaptive RAM and VRAM residency under pressure.
  - `mxbfrpz9-u-fqfl57` - attribute the 43-48 vs 73.5 tok/s gap.
  - `mxbfrpz1-6-7xn6p2` - physical-RAM pacing gate.
  - `mxbfrpz3-g-24skq7` - VRAM pressure behaviour.
  - `mxbfrpz6-o-gt3zx9` - one declared pressure and recovery cycle.
- `mxbfry0w-12-tp8e6m` - cold-boundary shader source.
- `mxbfry12-18-oyjyur` - rebuild the D: host-RAM harness, matched 8K.
- `mxbfkfhl-2-isxhm7` - this attempt (result comment attached).

## Limits

- One attempt, and it was invalid; no pooled rate or spread can be computed.
- Sampling: temperature 0.6, top-k 20, top-p 0.95, seed 42, thinking on, 8,192 cap.
  The cap exhaustion is not attributed to a specific cause.
- No matched control arm, no occupied-128K context, no VRAM pressure, no
  near-limit host pressure.
- The comparison crosses two profile pins and two native bundles; the only shared
  property is the mapped adaptive load path.

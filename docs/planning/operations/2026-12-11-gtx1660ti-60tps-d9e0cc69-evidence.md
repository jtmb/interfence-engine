# GTX 1660 Ti 60 tok/s goal — execution evidence

Main card `mxjbuvyu-61-amg4og`; engine screen `mxjbzotj-68-fzxoew`.

The initial copy of
`docs/planning/operations/2026-12-11-gtx1660ti-60tps-d9e0cc69.md`, in
commit `120992a`, was byte-identical to the independently accepted plan.
That original file's SHA-256 was
`fde8fe8f9cad03a5cefe6d7dacff7feff3a167e028d6ba2c317491b70a15da59`.
The active revision adds the owner's recurring research/build/test direction
without changing the acceptance requirements.
Earlier live decode and SVG evidence is in
`docs/benchmarks/results/2026-12-11_ornith-pelican-decode.md`.

## Guarded test boundary

The saved stop was `stopped_requires_review`, matched its original report and
contained the same recorded process identity. That report confirmed retirement
and named `Required telemetry watchdog timeout at unknown` as the reason.
The repository's `retryable_retired_stop` returned **false** for these exact
records. The installed controller's in-app browser health response showed
Ornith selected, `loaded: false` and `max_context: 131072`. There was no
listener on the controller's private backend port immediately before the
sensor probe. No stop record was cleared, no backend was started, and no
changes were deployed.

`GuardedTelemetry` now exposes its current collection step to the existing
watchdog before Event Log reads, PDH collection and each PDH counter format
call. After a successful validated sample it returns to `idle`. This changes
diagnostic attribution; sample order, freshness timestamps, deadline, floors,
and recovery policy are unchanged.

Eight bounded reads of the same adapter, with the model unloaded:

| Phase | Count | Median (ms) | Max (ms) |
| --- | ---: | ---: | ---: |
| System Event Log | 8 | 0.773 | 0.873 |
| PDH collection | 8 | 0.085 | 0.094 |
| PDH formatting, per counter | 56 | 0.001 | 0.003 |
| Whole sample | 8 | 0.895 | 1.017 |

All samples were fresh against the unchanged 1,000 ms watchdog. This verifies
idle reader behavior; the earlier timeout was not reproduced under these
conditions, and its cause remains unknown.

## Verification

- 48 focused CPU checks passed: device telemetry, guard policy and sample
  timing, event cursor, and Pelican completion handling.
- The existing blocked-sampler watchdog case passed with an isolated
  synthetic plan and an owned temporary directory. It used injected
  process and telemetry fixtures, so it did not load weights or start
  a real backend.
- The broader legacy guard suites could not pass on this host: they require
  private Qwen3.6 profile files and a historical fixture directory that are
  absent. The combined telemetry/allocation suite reported 67 fixture errors
  across 97 tests; the backend suite failed during import on the missing
  guarded profile. No production fixture or guard was replaced.

## Current acceptance

The best live result remains 26.435 tok/s with a valid, unedited Pelican SVG.
No eligible 60 tok/s candidate or near-filled 128K comparison exists. Live
screening requires a supported, independently reviewed resolution of the
preserved watchdog stop and a verified controller ownership boundary.

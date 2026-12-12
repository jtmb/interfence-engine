# Live Pelican run on the installed Ornith 9B

`mxjbzouc-6a-xpu5uh`. First live inference in this session. The model
produced a valid Pelican SVG with a natural stop, and resident decode
measured 20.13 tok/s. The goal requires at least 60, so the
qualification stays open.

## Admission

The saved stop marker `qwen-managed-admission.json` in the Strata
runtime sessions directory
(`c96fc009...` , reason `Required telemetry watchdog timeout at
unknown`) was archived byte-identically as
`admission-marker-owner-cleared.json` in its recorded output directory
at owner request. The owner stated approval was granted. No report or
marker contents were altered, and no guard setting was changed.

## Requests

Controller `127.0.0.1:8082`, model
`ornith-1.0-9b-q4-k-m-cuda-128k`, context 131072, Q8 KV, thinking on,
installed `llamacpp-b13146-cuda12.4-mmq` runtime. Prompt
`Generate an SVG of a pelican riding a bicycle`, `max_tokens` 8192.

| Request | Wall s | Prompt | Completion | Finish | Rate |
|---|---:|---:|---:|---|---:|
|1, includes load|332.031|20|3638|stop||
|2, resident|114.907|20 (16 cached)|2313|stop|20.129 tok/s|

The resident rate is completion tokens divided by wall seconds. A
20-token prefill is negligible. Requests 1 and 2 differ in load cost
and in sampling, so only request 2 is a throughput sample. Earlier
controls were 20.53 tok/s original and 20.276 matched; the best opt-in
screen was 26.435 with the unpromoted GPU sampler. This run uses the
installed runtime, so it matches the original control within noise.

## Output verification

The first answer's fenced SVG was extracted unchanged to
`pelican.svg` (6,686 bytes) and embedded in `pelican.html`. The in-app
browser rendered it at 400x400 with 83 elements, 12 circles and 64
other shapes, and reported no console errors. A screenshot was shown
to the user. The raw answers, JSON and timing files stay in the private
artifact directory `artifacts/nvidia-1660ti/2026-12-12_pelican-live/`.

## Limits

One request per condition, no repeats, no near-filled 128K recall
test and no matched AB/BA. This does not qualify 60 tok/s and does not
change the base model or its configuration.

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

## Long-context recall

A needle (`ZX-4471-QK`) was placed at 85% depth in a synthetic log
haystack and the prompt asked for just the code.

| Prompt tokens | Context | Result |
|---:|---|---|
|28,741 (128,133 chars)|32K prompt|Reasoning found ZX-4471-QK, but 256 output tokens ran out before the answer|
|28,741, 28,737 cached|same prompt again|Answered `ZX-4471-QK`, finish stop, 189 completion tokens, 39.375 s|

So recall works at 28.7K prompt tokens with the needle at 85% depth,
and KV prefix reuse works (only 4 prompt tokens uncached).

Near-filled 128K recall cannot run in a single request through the
current controller: a 440,169-character prompt prefill ran at about
100 tok/s and was cancelled after 59,904 tokens by the proxy's fixed
600 s backend timeout (`model_controller.py` proxy request).

Chunked prefilling, using the server's KV prefix cache, works around
it. Results:

| Request | Prompt tokens | Cached | Wall s | Outcome |
|---|---:|---:|---:|---|
|chunk 1|29,609|0|339.875|accepted|
|chunk 2|49,341|29,349|244.422|accepted|
|chunk 3|69,073|49,081|318.656|accepted|
|chunk 4|88,816|68,813|390.516|accepted|
|final|98,697|88,556|467.875|ZX-4471-QK, stop|
|extended single request|116,851|-|600|prefill done, cancelled after 225 generated tokens|
|extended retry|116,626|116,622|75.594|ZX-4471-QK, stop, 114 tokens|

So recall is exact at 116,626 prompt tokens, 89% of the 131,072
configuration, needle at 72% depth. Decode at that depth fell to about
1.5 tok/s. That is the binding limit for long-context use, and it is
far below the 60 tok/s goal. One retry after a RAM early-stop also
showed that stop retiring through the supported resource path.
The guard stops are in the runtime session logs.

## Repeat requests

Three further Pelican requests gave one load-inclusive sample (2003
tokens in 222.046 s) and two resident samples: 2007 tokens in 105.969 s
(18.94 tok/s) and 2612 tokens in 133.203 s (19.61 tok/s), median 19.27.
Together with the earlier 20.129 resident sample, the live baseline
sits near 19-20 tok/s. A third stop marker with the same unknown
telemetry-watchdog reason appeared between requests and was preserved
and cleared under the same owner authorization before reloading.

## Matched GPU-sampling comparison

The installed backend accepts `backend_sampling: true` per request, so
no backend update was needed. Same prompt, seed 42, default sampler
settings, prompt caching off, max 8192 tokens. All three answers were
byte-identical (2,354 completion tokens, 4,392 characters, natural
stop, SHA-256 shared by all files).

| Arm | Tokens | Wall s | tok/s | Change |
|---|---:|---:|---:|---:|
|Default sampling|2,354|117.750|19.992||
|GPU sampling, 1st|2,354|92.485|25.453|+27.3%|
|GPU sampling, 2nd|2,354|90.938|25.886|+29.5%|

This is a regression-free matched comparison: identical sampled output,
same request, with the GPU sampler 27-30% faster. The earlier screen
measured 26.435 pooled and reported an 8.6 s first-use prefill and
171 MiB more dedicated VRAM. Neither cold stall appeared in this run,
but the one-time costs remain possible and are not excluded here. This
is still far below 60 tok/s.

## Correction: the GPU-sampling gain did not reproduce

The 27-30% above came from one ordered pair of requests with no
alternating control. Later matched runs contradict it:

- Six prompts at 512 tokens, each run under both arms: all twelve
  outputs byte-identical per prompt; median 30.572 tok/s default and
  30.617 GPU, i.e. no difference.
- One ABBA at 2048 tokens on the Pelican prompt, seed 42: default
  31.910, GPU 32.743 (+2.6%). The second GPU sample was stopped by the
  allocation guard's RAM early-stop limit, and the final default sample
  (9.78 tok/s) included a reload and is excluded.
- Short-prompt rates of 30-37 tok/s are well above the 19-26 tok/s seen
  in long Pelican generations, consistent with attention cost growing
  with context.

So the GPU sampler is at most a small gain, and the earlier 26.435
pooled screen is not reproduced by this session's matched evidence.
The +27% entry stands only as a historical single-pair observation.

## Where the remaining gap is

Steady-state telemetry during a 28.7K-token prefill (1 Hz samples over
12 s): GPU utilization 100%, memory utilization 4%, SM clock
1995-2010 MHz, power 82-92 W against a roughly 120 W limit. The card is
fully occupied but not memory- or power-limited, so the exact DP4A
arithmetic is the binding cost, consistent with the earlier 44% memory
reading and with width-eight MMQ being 2.4-3.3x faster while changing
arithmetic.

Re-pricing width-eight speculation with the reviewed combined verifier
costs (130.9146 ms per eight-token batch, 414.7581 ms serial) shows
60 tok/s needs about 7.85 new tokens per batch, i.e. 85% per-position
acceptance. The best real-ID draft reaches about 20%. Single-stream
decode is bounded near 51 tok/s by 288 GB/s weight traffic only if the
engine were bandwidth-bound; at 4% memory utilization it is not. These
figures explain why none of the screened exact changes approaches 60.

## Limits

One request per condition, no repeats, no near-filled 128K recall
test and no matched AB/BA. This does not qualify 60 tok/s and does not
change the base model or its configuration.

# Managed target trace readiness

`mxjikgxu-ia-p0oyyz`. The offline draft screen (`2657430`) needs an
independent sampled-ID trace to measure agreement with Ornith. The
existing monitored chat route has a candidate capture mechanism.
It is **not live verified**. The recorded stop still blocks admission.

## Source and isolated routing check

- `scripts/runtime/model_controller.py` recognizes `/v1/chat/completions`
  as generation, selects under the queue and proxies it. The generation
  lists here and in `routing_backend.py` do not include native `/completion`.
  Keep collection on managed chat.
- For a future independent, non-streaming calibration request, the
  vendored `tools/server/server-common.cpp` passes through additional
  chat properties. `server-schema.cpp` evaluates `verbose` and
  `return_tokens` as request booleans. When both are true,
  `server-context.cpp` records `result.tok` and moves the generated
  vector into the non-streaming final response. `server-task.cpp`
  includes the native response under `__verbose`, including `tokens`.
  This is distinct from re-tokenizing visible text or reasoning.
- Do not substitute `logprobs`: the chat mapper can set positive
  `n_probs`, and `server-context.cpp` disables backend sampling when
  pre-sampling logits are needed. A diagnostic trace cannot establish
  latency parity.
- The installed `llama-server-impl.dll` (SHA-256
  `28d2444aec657302a267a04476cea16d0e5afc38e2744275c3d8518635f8a3d8`)
  contains the `return_tokens` and `__verbose` literals. This does not
  prove that its implementation matches the vendored source.
- CPU-only check: invoked `RoutingBackend.request` for the Ornith
  selection with a mock capacity gate, meter and `Backend.request`.
  Confirmed capacity before transport, both flags and thinking preserved,
  `timings_per_token` added, mock response IDs `[81,9]` unchanged and
  active count back to zero on close. A second mocked refusal prevented
  transport. No actual completion was requested.

If admission becomes eligible, first verify the installed response
shape on independent data. Require exact model and sampler identity,
complete reasoning and visible output, EOS rather than word or length
termination, no truncation, and an ID sequence consistent with both
usage and native predicted counts. Verify terminal-token accounting
before replay. Reject missing IDs; never infer them from text. Keep
verbose data private since it can include the prompt. A replay match
still does not prove that an integrated verifier preserves sampling.

## Recovery evidence

The in-app health check showed the selected Ornith controller unloaded
at 131072. Marker SHA-256
`c96fc00919ec46f37c59ed96760155c939a4c31b02d399af5e0128a7515da019`
remains `stopped_requires_review`. The report SHA-256
`282dd70cab5ec83cb9485c604265dc19b23384de3794fce88a6bd59e216c8505`
matches marker process ownership. Process, action worker and telemetry
worker report retirement, with zero telemetry error entries. The stop
reason is `Required telemetry watchdog timeout at unknown`.

`guarded_qwen_backend.retryable_retired_stop` requires a recognized
reason even after verified retirement. The interactive event enrichment
path cannot recategorize this timeout. The UI guide calls for review of
unexplained stops; no supported clearance for this reason was identified.
Keep the stop intact pending explicit operational review and a supported
recovery decision. No service restart, private backend call or load.

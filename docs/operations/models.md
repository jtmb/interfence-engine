# Models and shared lifecycle

The authoritative catalog is `D:\Codex\strata\models.json`; it contains no keys
or private profiles. The public endpoint is `http://192.168.0.13:8082`; the
shared controller owns one private loopback backend on port 19082. All clients use
that controller—do not start a separate model server or private backend.

- `GET /v1/models` lists admitted public`models` entries only.
- `GET /v1/status` reports the actual model, loaded state and activity.
- `POST /v1/load` accepts `{"model": "NATIVE_MODEL_ID"}`. Optional
  `"only_if_unloaded": true` refuses replacement of any resident model under the
  same queue lock; the app uses this for opt-in startup loading.
- `POST /v1/unload` unloads only the active model.
- Authenticated monitor/status GETs never load a model or extend the 300-second
  idle timeout. Unknown models return 404; busy requests return 503 with
  `Retry-After` rather than interrupting another client.

Only native Strata/llama.cpp profiles whose model exists under
`F:\Strata-data\models` are admitted by the installed owned-library policy.
LM Studio's separate `F:\models` library and settings remain untouched. Publisher
and GGUF format are not exclusion criteria inside our folder. This is a registered
profile loader, not automatic registration of every file copied into the folder.

The library has seven available profiles, including one Ornith choice. Temporary
variants live in the separate, unadvertised`benchmark_models` map and must not be
appended to public`models` during benchmark staging. Authenticated explicit
`POST /v1/load` requests may select those IDs under the same queue, owned-library
checks and resource guards. The native app reads only public`models`, including
in offline mode, and refreshes it every two seconds. No app rebuild was required
for [the45-to-seven curation](2026-11-09-model-picker-curation.md).

The native app's **Backends** page checks official releases and explicitly stages
SHA-256-verified updates. `POST /v1/backend-updates/activate` serializes activation
or rollback, refuses loaded models and checks saved CLI options before activation.
Stock llama.cpp selections do not override custom guarded/MTP profiles. See
[the delivery record](2026-11-09-model-library-backends.md).

The controller serializes model changes, waits for complete streams, proves
engine retirement before replacement and refuses replacement when retirement is
unconfirmed. `strata-latest.ps1 -Action Serve` starts the controller without
loading a model; `Start` loads the catalog default or a selected catalog entry.

Profiles remain the source-controlled runtime responsibility in
`scripts/runtime/`. A profile change requires the appropriate runtime checks and,
for a benchmark change, the [benchmark protocol](../benchmarks/protocol.md).
Model weights, credentials, sessions and unrelated workloads are preserved.

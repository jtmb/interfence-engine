# LM Studio control parity inventory - 2026-12-08

Card `mxe9ji5k-8-1pz8ik`, step 1: inventory only. Revised after preliminary
Reviewer notes. This page compares the **public** LM Studio controls documented
at <https://lmstudio.ai/docs/> with what this Interfence checkout actually
provides. It is read-only work: no LM Studio local settings and no `F:\models`
were read, no service was started, no model was loaded and no dependency was
added.

Statuses are parity statuses for this inventory, not a change to any product's
declared feature status.

**The primary status is the native app UI.** A capability that exists only
through the controller API, the launcher CLI or a fixed profile is recorded
separately in the *Other surface* column, never upgraded into a UI status.

| Status | Meaning for the UI column |
| --- | --- |
| **Have** | The app exposes an operator-usable control that does the same job. |
| **Partial** | The app exposes only part of the control, or only a read-only view. |
| **Missing** | No app surface. API/CLI/fixed support, if any, is recorded separately. |

Other-surface values: **Have**, **Partial**, **Missing**, **Fixed** (only a
saved file or external configuration), or **N/A**.

Applies-to values: **Controller** (shared controller on 8082), **Official**
(official Strata engine on 8083), **Both**, or **N/A**.

Owners named in the tables:

- **App** - Interfence Engine desktop UI (`scripts/runtime/interfence-engine/`).
- **Controller** - shared HTTP controller (`scripts/runtime/model_controller.py`).
- **Backend** - the llama.cpp/Strata engine and saved model profiles behind the
  controller (`routing_backend.py`, `guarded_qwen_backend.py`, `cybertiel_model.py`).
- **Official** - the separate official Strata engine on 8083 (`official.rs`).
- **Runtime** - launcher, credentials and catalog scripts, including the
  packaged copies under `app/control/`.

LM Studio references use the short labels mapped to full URLs under
[Sources](#sources).

## Required controls

| Control | LM Studio public control | UI | Other surface | Applies | Owner | Interfence source | Evidence or stated gap |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Model search | Discover-tab keyword search, `user/model` search and full Hugging Face URLs (`download-model`); `lms get` searches repositories (`lms-get`). | **Partial** | **Missing**: controller `/v1/models` lists owned models only; no CLI search. | **Both** | App + Controller + Official | `ui.rs:225-263`; `main.rs:67-71`; `model.rs:66-90`; `model_controller.py:751-767`; `official.rs:32-51` | The searchable list is the combined list: `snapshot()` starts from `local_models()` and extends with official-engine models (`main.rs:67-71`), and the library loop filters `self.snap.models` (`ui.rs:241-242`). It covers local profiles plus official rows only. No remote or Hugging Face search. LM Studio's `F:\models` library is deliberately excluded (`model_library.py:1-44`; `app/README.md:175-180`). |
| Model download | Built-in Hugging Face downloader with quantization choice (`download-model`); `lms get <model>@<quant>` (`lms-get`); REST download and download status (`rest`). | **Missing** | **Missing**: no product API/CLI. Pinned developer scripts only. | **N/A** | Runtime / model library (scripts only) | `app/README.md:9`; `acquire_qwen36.py:27-28`; `acquire_qwen36_llamacpp.py:114-122`; `agentic9b_models.py:108,182` | No app or controller download path and no download-status route. The pinned scripts are developer acquisition, not a control; the retired-artifact entry point now refuses. Benchmark dataset downloads (`benchmark_datasets.py`) are evaluation data, not model weights. |
| Per-model load | Model loader per model; `lms load`; REST load/unload (`lms-load`; `rest-load`). | **Have** | **Have**: API `/v1/load`; CLI `strata-latest.ps1` Start/Serve. | **Both** | App + Controller + Backend + Official | `ui.rs:146-153,331-343`; `main.rs:145-179`; `model_controller.py:855-927`; `official.rs:91-116`; `strata-latest.ps1:152-160`; `app/control/strata-latest.ps1` | Exact saved profile is loaded or unloaded through the authenticated controller, with confirmation and one resident model. The official engine start is a separate model load path that does not use a saved profile. The LM Studio engine adapter preserves LM Studio's own load settings (`lmstudio_backend.py:44-56`). |
| Reusable chat presets | Config presets bundle a system prompt and sampling parameters; the docs state load parameters are **not** included in the new preset format (`presets`). | **Missing** | **Missing** | **N/A** | - | `ui.rs:100` | No chat view, so no reusable chat preset manager. Saved model profiles are not chat presets. |
| Per-model load defaults | Per-model default load settings used wherever the model loads (`per-model`). | **Partial** | **Fixed**: external `models.json` and profile files; no API/CLI editor. | **Controller** | App + Runtime | `ui.rs:265-289,323-330`; `model.rs:66-82`; `app/README.md:200` | The inspector and profile dialog are read-only. Profiles are edited outside the checkout; no editor, import or export. |
| GPU offload | `lms load --gpu` with 0-1, off or max (`lms-load`); GPU offload in the load dialog and per-model defaults (`per-model`); memory estimate. | **Partial** | **Fixed**: saved profile placement plus admission guards. | **Controller** | Backend + Controller guards | `cybertiel_model.py:215-219,229-230,279-290`; `expert_placement.py:1-6`; `interactive_guard_settings.py:11-32` | The app shows profile details read-only and has no offload control or estimate. Placement is fixed in the saved profile (`--n-gpu-layers 99`, Vulkan device, CPU expert override, draft GPU). CPU expert placement is **profile-dependent and load-time**: a profile opts in through `placement_capabilities`, and the adapter extends the saved contiguous CPU gate/up prefix at load; it is not a runtime knob. GPU/VRAM admission guards adapt separately. |
| Context | Context length at load (`lms-load --context-length`; REST `context_length` in `rest-load`); per-model default (`per-model`). | **Partial** | **Fixed**: `--ctx-size 131072` plus an identity check. | **Both** | Backend + Controller | `cybertiel_model.py:223-224`; `model_controller.py:353-358`; `strata-latest.ps1:26-27`; `ui.rs:171-173`; `official.rs:39-51` | The profile pins 131072 and the controller/app checks require `max_context == 131072`. The app displays capacity; it cannot change it. The official engine reports its own context in inventory. |
| KV / flash | REST load exposes `flash_attention` and `offload_kv_cache_to_gpu` (`rest-load`); flash attention is also a per-model default (`per-model`). | **Partial** | **Fixed**: saved profile. | **Controller** | Backend | `cybertiel_model.py:231-236,283-286`; `ui.rs:283` | The profile pins `--flash-attn on`, target K/V `q8_0` and draft K/V `q8_0`; the inspector displays the KV types. No toggle or KV-quantization control. LM Studio's exact KV-quantization options were not confirmed on the fetched pages. |
| Server on/off | Developer-tab Start server; `lms server start/stop/status` (`server`; `server-start`); headless daemon (`headless`). | **Partial** | **Have**: API `/v1/retire`; CLI `strata-latest.ps1 -Action Stop`. | **Both** | Controller + Runtime + Official | `ui.rs:117,120,163`; `main.rs:181-185`; `strata-latest.ps1:58-97,99-146`; `app/control/strata-latest.ps1`; `model_controller.py:860-872`; `official.rs:91-136` | The app can start the controller and start/stop the official engine, but it has no control to stop the controller. Controller stop is API/CLI only. |
| Port | Server Port setting (`server-settings`); `lms server start --port` (`server-start`). | **Partial** | **Fixed**: external runtime config. | **Both** | Controller + Runtime | `main.rs:51`; `ui.rs:115,165`; `model_controller.py:160,1272-1274`; `official.rs:9`; `strata-latest.ps1:5,13` | Ports are compatibility identities: public 8082, private backend 19082, official engine 8083. The app displays and copies `192.168.0.13:8082` and hard-codes that address for every controller call (`main.rs:51`); it has no port editor. Values live in external config. |
| API key | Require Authentication switch, API token create/edit/delete with permissions, Bearer usage (`authentication`; `server-settings`). | **Missing** | **Fixed**: DPAPI-protected key file plus `STRATA_API_KEY` environment. | **Controller** | Controller + Runtime | `model_controller.py:626-629,694-713,1253-1255`; `strata-latest.ps1:29-36`; `app/control/strata-latest.ps1`; `app/README.md:215-217`; `official.rs:23` | One mandatory Bearer key, compared in constant time, protects all `/v1/`, `/api/`, metrics and status routes. The app consumes the existing credential in memory and redacts logs. The official engine client uses a fixed `Bearer local` (`official.rs:23`), so token management does not apply to it. No auth-off switch and no multi-token management or permissions. |
| CORS / LAN | Enable CORS switch and Serve on Local Network switch (`server-settings`); `--cors` and `--bind 0.0.0.0` (`server-start`; `serve-on-network`). | **Missing** | **Fixed**: configured bind host plus a strict Origin check; no CORS toggle. | **Controller** | Controller + Runtime | `model_controller.py:708-713,1272-1274`; `ui.rs:115` | LAN serving follows the configured bind host (the app displays a LAN address), but there is no CORS toggle or `Access-Control-Allow-Origin`; a browser Origin must equal Host. The bind address is external config. |
| JIT / idle / TTL | JIT loading on by default, Idle TTL default 60 minutes with per-request `ttl`, Auto-Evict and "Only keep last JIT loaded model" (`ttl`; `headless`; `server-settings`); `lms load --ttl` (`lms-load`). | **Missing** | **Partial**: `POST /v1/idle`; no per-request TTL. | **Controller** | Controller | `model_controller.py:371,572-590,838-854,916-934,464-489`; `HANDOFF.md:86-88`; `app/README.md:26` | Global idle unload exists (source default 300 s; `POST /v1/idle` accepts 0..86400; the handoff records 3,600 s in the observed deployment). A generation request can select and load a catalog model, and switching retires the previous backend. No per-request TTL, JIT on/off switch or auto-evict/retention policy, and no app control. |
| Chat | ChatGPT-like chat UI with threads, folders and split view (`chat`); stateful chats and `/api/v1/chat` (`rest`); OpenAI/Anthropic chat endpoints. | **Missing** | **Partial**: stateless chat endpoints proxied; no stateful chat API. | **Controller** | Controller + Backend | `model_controller.py:928-933`; `ui.rs:100` | Inference endpoints only (`/v1/chat/completions`, `/v1/completions`, `/v1/responses`, `/v1/messages`). The app has six views and no chat; external clients such as OpenCode supply the chat. No stateful chat store. |
| Structured output | JSON schema through `response_format` on chat completions (`structured-output`). | **Missing** | **Partial**: `response_format` is proxied; the engine implements grammars. | **Controller** | Backend | `routing_backend.py:260-277`; `scripts/benchmarks/qwen36_performance_screen.py:172`; `native/llama.cpp/scripts/server-test-structured.py` | The controller passes `response_format` to the llama.cpp/Strata backend, and an Interfence benchmark request uses `json_object`. Upstream llama.cpp ships a structured-output test script. No app schema control and no Interfence-side qualification; the capability is inherited from the engine. |
| Speculation / draft | Draft Model picker in the chat sidebar; matching vocabulary; draft runs beside the main model (`spec-decoding`). | **Partial** | **Fixed**: saved profile. | **Controller** | Backend | `cybertiel_model.py:261-262,273-290`; `model.rs:21-22`; `ui.rs:283`; `prepare_ornith_draft_vocab.py` | Integrated MTP is pinned (`--spec-type draft-mtp`, depth 3, draft KV/device/sampling) and the inspector shows the depth. Draft-vocabulary preparation scripts exist. No draft-model picker or toggle; MTP depth is profile-fixed. |
| Logs | `lms log stream` for model input/output and server logs, with filters, JSON and prediction stats (`log-stream`); app logs. | **Partial** | **Missing**: no model input/output or per-request stats stream. | **Controller** | App + Controller | `ui.rs:290-322`; `native_log_observer.py:1`; `start_runtime.py:25`; `model.rs:49-65` | The app reads engine, controller-output and controller-error tails, with filter, follow, pause, copy and Bearer redaction; the controller writes `server.stdout.log` / `server.stderr.log`. It does not expose the strings sent to or received from the model, JSON logs or prediction stats. Official-engine logs are not routed (`model.rs:49-65`). |
| Resource monitor | App resource display; request stats via `lms log stream --stats` (`log-stream`); memory estimate via `lms load --estimate-only` (`lms-load`). | **Partial** | **Have**: `/metrics` and the monitor web page. | **Controller** | App + Controller + Backend | `ui.rs:168-183`; `model_controller.py:535-570,768-778`; `routing_backend.py:226-243`; `monitor_bootstrap.py:84-106` | The app shows decode rate, last prefill, context capacity and active requests. `/metrics` and the monitor page exist, but the routing backend returns empty hardware fields for llama.cpp, so hardware depth depends on the upstream serve telemetry. No per-process CPU/GPU monitor in the native app. |
| Eject | Unload/eject model; `lms unload [--all]` (`lms-load`); REST unload (`rest`). | **Have** | **Have**: API `/v1/unload`; CLI Unload/Stop. | **Both** | App + Controller + Official | `ui.rs:151-152`; `model_controller.py:905-915`; `strata-latest.ps1:58-97`; `app/control/strata-latest.ps1`; `lmstudio_backend.py:57-74`; `official.rs:118-136` | App Unload, `POST /v1/unload`, launcher Unload/Stop, the LM Studio adapter's preserving unload, and official-engine Stop. No `--all`, because the controller keeps one model by design. |

### Required-control tally (re-baselined)

19 rows after splitting load defaults from chat presets:

- **UI: Have 2** (per-model load, eject), **Partial 10** (model search,
  per-model load defaults, GPU offload, context, KV/flash, server on/off, port,
  speculation/draft, resource monitor, logs), **Missing 7** (model download,
  reusable chat presets, CORS/LAN, JIT/idle/TTL, chat, structured output,
  API key).
- **Other surface: Have 4** (load, server stop, monitor, eject), **Partial 3**
  (JIT/idle, chat, structured output), **Missing 4** (search, download, chat
  presets, log stream), **Fixed 8** (load defaults, GPU offload, context,
  KV/flash, port, API key, CORS/LAN, speculation).

## Additional public LM Studio controls

Controls verified on the fetched official pages beyond the requested list. Same
UI-primary vocabulary.

| Control | LM Studio public control | UI | Support elsewhere | Owner | Interfence source | Evidence or stated gap |
| --- | --- | --- | --- | --- | --- | --- |
| Import local model files | `lms import <path>` and the expected models directory (`import-model`). | **Missing** | Developer scripts only. | Runtime / model library | `prepare_models.py:1`; `curate_model_catalog.py:1` | The app is not an importer and has no import button. `prepare_models.py` and `curate_model_catalog.py` prepare and curate profiles outside the app. |
| Preset sharing / publishing | Import from file or URL, publish, pull and push preset revisions (`presets`). | **Missing** | None. | - | - | No preset exchange surface. Profiles are managed outside the checkout. |
| Prompt template | Jinja or manual prompt template editor per model (`prompt-template`). | **Missing** | Fixed: the model's own template via `--jinja`. | Backend | `cybertiel_model.py:245` | No template editor; the app inspector is read-only. |
| Parallel requests | Max Concurrent Predictions, continuous batching, default 4 (`parallel-requests`). | **Missing** | None: `--parallel 1` and a serialized queue. | Backend + Controller | `cybertiel_model.py:225-226`; `model_controller.py:67-106` | Requests queue through the FIFO gate; they do not batch. |
| MCP servers (app and API) | MCP client in the app; per-request MCP via API; `mcp.json` servers (`mcp`; `server-settings`; `rest`). | **Missing** | None. | - | `model_controller.py:704` | `/mcp` is only a protected path the controller proxies. No MCP client, `mcp.json` handling or per-request MCP in this checkout. |
| RAG chat with documents | Attach documents to chat messages (`rag`, listed in the docs index). | **Missing** | None. | - | - | No document chat or retrieval in the app or controller. |
| Embeddings | OpenAI-compatible embeddings endpoint (`embeddings`). | **Missing** | Generic proxy only; not an embeddings control. | Backend | `model_controller.py:945` | No advertised embeddings route and no embedding model in the catalog. Unknown paths fall through the generic proxy. |
| Tool use | OpenAI-compatible tool calling (`tools`). | **Missing** | Partial: tool payloads are proxied. | Backend | `routing_backend.py:260-277`; `docs/operations/status.md:45-48` | Tool payloads pass unchanged to the engine and tools were observed working on the Qwen4 llama.cpp path. No app tool UI and no Interfence-side test for the managed CyberTiel profile. |
| Responses API | OpenAI-compatible `/v1/responses` (`rest`). | **Missing** | Have: explicit controller route. | Controller | `model_controller.py:928-933` | API only; no app surface. |
| Anthropic Messages API | Anthropic-compatible `/v1/messages` (`rest`). | **Missing** | Have: explicit controller route. | Controller | `model_controller.py:928-933` | API only; no app surface. |
| Jev Decisions | Jev-compatible System One decisions endpoint (`rest`). | **Missing** | None. | - | - | No route or implementation. |
| Stateful chats / streaming events | `/api/v1/chat` stateful chats and streaming events (`rest`). | **Missing** | None. | - | - | No stateful chat store or event stream; only stateless inference proxies. |
| REST model download + status | `POST /api/v1/models/download`, `GET /api/v1/models/download/status` (`rest`). | **Missing** | None. | - | - | No download routes. |
| REST list / load / unload | `/api/v1/models`, `/api/v1/models/load`, `/api/v1/models/unload` (`rest`). | **Missing** | Partial: `/v1/models`, `/v1/load`, `/v1/unload` (OpenAI-style). | Controller | `model_controller.py:751-767,855-927` | The API exists but does not match LM Studio's `/api/v1/*` request/response shapes, and the app does not expose it. |
| Runtime management | `lms runtime ls/get/select/remove/update` (`lms-runtime`); LM Runtimes in the app. | **Have** | Have: controller activation API. | App + Controller | `backends.rs:46-90`; `backend_updates.py:1`; `app/control/backend_updates.py`; `model_controller.py:877-904` | The Backends page checks, downloads, verifies, activates and rolls back llama.cpp and Strata engine releases, with unloaded-controller checks. |
| Headless daemon / service | llmster daemon or headless desktop app, auto server start (`headless`; `daemon`). | **Partial** | Have: owned headless controller process. | Controller + Runtime | `start_runtime.py:21-27`; `strata-latest.ps1:99-146`; `app/control/start_runtime.py` | The app can start the controller, which runs headless as an owned process with an ownership receipt. No service install, login startup or daemon status control in the app. |
| LM Link | Route workloads across devices (`lmlink`). | **Missing** | None. | - | - | No multi-device routing or link control. |
| Themes / languages | UI modes, themes and 26+ languages (`themes`; `languages`; `modes`). | **Partial** | None. | App | `ui.rs:11-30` | One dark theme and English strings; no theme or language selector. |
| CLI | `lms` covers chat, get, load, ls, ps, server, runtime, daemon, link (`cli`). | **Missing** | Partial: PowerShell launcher plus separate Python entry points. | Runtime | `strata-latest.ps1:1`; `app/control/strata-latest.ps1` | `strata-latest.ps1` covers Start/Status/Unload/Stop/Serve. There is no single command surface for search, download, chat or runtime management. |
| Publish / clone / login, model.yaml | Hub artifacts, `lms push/clone/login`, `model.yaml` (`cli`; docs index). | **Missing** | None. | - | - | No publishing, cloning or model-definition surface. |
| Estimate-only load | `lms load --estimate-only` prints a memory estimate without loading (`lms-load`). | **Missing** | None. | - | - | No estimate path; memory guards are evaluated during an actual load. |
| Remote host operations | `lms load/unload --host` for a remote instance (`lms-load`). | **Missing** | Partial: the controller can bind on the network. | App + Controller | `app/README.md:29-31`; `model_controller.py:1272-1274` | The desktop app is deliberately bound to the fixed local controller address and has no remote-host mode. |

### Additional-control tally (re-baselined)

22 rows: **UI Have 1** (runtime management), **Partial 2** (headless
daemon/service, themes/languages), **Missing 19**. Support elsewhere is mostly
absent: the notable non-UI capabilities are the explicit `/v1/responses` and
`/v1/messages` routes, the OpenAI-style list/load/unload API, the launcher CLI
and the generic inference proxy.

## Provisional order for step 2 (unapproved)

Step 2 awaits agreement. The order below is a proposal only; it is not agreed,
it does not change any status above, and no priority is claimed.

1. **Existing app controls first** - per-model load, server start, logs, eject,
   resource monitor, runtime management.
2. **Guarded profiles and network next** - GPU offload, context, KV/flash,
   speculation/draft, per-model load defaults, port, API key, CORS/LAN,
   JIT/idle/TTL, model search.
3. **New download and chat last** - model download, chat, reusable chat presets,
   structured-output UI, parallel requests, MCP, RAG, embeddings.

Step 2 starts only after Reviewer and owner agreement on this order.

## Interfence-only surfaces

No matching control was verified on the fetched LM Studio pages. This is not a
claim that LM Studio lacks an equivalent.

- **Memory guards and adaptive residency** - editable RAM/commit admission and
  stop limits, dedicated-VRAM reserve, shared-GPU growth limits, paging checks,
  request admission and physical working-set adaptation
  (`interactive_guard_settings.py:11-32`; `guards.rs:119-234`;
  `residency_policy.py:1`; `physical_residency.py:1`). Applies to the controller.
- **Benchmark workspace** - speed, MMLU and GSM8K suites, dataset setup, saved
  history and comparison charts through the controller
  (`benchmark_service.py:138-405`; `ui.rs:380-399`). Applies to the controller.
- **Shared single-controller ownership** - one authenticated endpoint, one
  private backend and at most one resident model, with a FIFO request gate and a
  Windows job object (`model_controller.py:1,67-156`). Controller.
- **Official Strata engine stack** - a second, explicitly started `q4_lite`
  engine on 8083 with its own inventory, start and stop
  (`official.rs:1-136`). Official.
- **Monitor metrics page and PCIe overlay** - `/metrics`, the served
  `/web/app.js` overlay and the monitor bootstrap
  (`model_controller.py:54-64,768-778`; `monitor_bootstrap.py:84-106`).
  Controller.

## Distinct subtasks, not shipped

An **app panel** and a **profile editor** are distinct subtasks. Neither is
shipped in this checkout: the profile inspector is read-only
(`ui.rs:265-289,323-330`) and the only editable model-adjacent settings in the
app are the memory guards (`guards.rs:119-234`). This inventory records their
absence; it does not agree on their scope or priority.

## Stated limits

- Only public LM Studio documentation was used. An installed LM Studio was not
  inspected, and its local settings and `F:\models` library were not read.
- Only the pages listed under [Sources](#sources) were fetched. Controls that
  exist in the LM Studio UI but are not documented on those pages (for example
  the exact KV-cache quantization options) are outside this inventory.
- Live deployment values - catalog contents, bind host, port and idle timeout -
  live outside this checkout. Source defaults and `HANDOFF.md` observations are
  labelled as such; they are not asserted as the current live configuration.
- This is feature-surface parity, not performance, quality or benchmark
  equivalence.
- No service was started, no model was loaded and no generation was sent.
- Rust UI statements are source-level; the packaged executable was not opened.
- Source references are `path:line` in code spans, not anchored links.
- Repository Python and release checks are delegated to the later verification
  step; this revision did not rerun them.

## Sources

LM Studio public documentation fetched 2026-12-08 (label -> URL):

| Label | URL |
| --- | --- |
| docs index | https://lmstudio.ai/docs/ |
| `download-model` | https://lmstudio.ai/docs/app/basics/download-model |
| `import-model` | https://lmstudio.ai/docs/app/advanced/import-model |
| `presets` | https://lmstudio.ai/docs/app/presets |
| `per-model` | https://lmstudio.ai/docs/app/advanced/per-model |
| `prompt-template` | https://lmstudio.ai/docs/app/advanced/prompt-template |
| `parallel-requests` | https://lmstudio.ai/docs/app/advanced/parallel-requests |
| `spec-decoding` | https://lmstudio.ai/docs/app/advanced/speculative-decoding |
| `chat` | https://lmstudio.ai/docs/app/basics/chat |
| `server` | https://lmstudio.ai/docs/developer/core/server |
| `server-settings` | https://lmstudio.ai/docs/developer/core/server/settings |
| `serve-on-network` | https://lmstudio.ai/docs/developer/core/server/serve-on-network |
| `authentication` | https://lmstudio.ai/docs/developer/core/authentication |
| `ttl` | https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict |
| `headless` | https://lmstudio.ai/docs/developer/core/headless |
| `rest` | https://lmstudio.ai/docs/developer/rest |
| `rest-load` | https://lmstudio.ai/docs/developer/rest/load |
| `structured-output` | https://lmstudio.ai/docs/developer/openai-compat/structured-output |
| `cli` | https://lmstudio.ai/docs/cli |
| `server-start` | https://lmstudio.ai/docs/cli/serve/server-start |
| `log-stream` | https://lmstudio.ai/docs/cli/serve/log-stream |
| `lms-load` | https://lmstudio.ai/docs/cli/local-models/load |
| `lms-get` | https://lmstudio.ai/docs/cli/local-models/get |
| `lms-runtime` | https://lmstudio.ai/docs/cli/runtime/runtime |

Pages linked from the fetched docs navigation but not fetched themselves
(`rag`, `mcp`, `embeddings`, `tools`, `themes`, `languages`, `modes`,
`lmlink`, `daemon`) are cited only for the control's existence, not for its
details.

Checkout evidence read for this inventory: `HANDOFF.md`,
`docs/operations/status.md`, `app/README.md`, `MEMORY.md`,
`scripts/runtime/` (controller, routing/backend, launch, guards, model library,
LM Studio adapter, benchmark registry) and
`scripts/runtime/interfence-engine/src/` (app UI, model metadata, guards,
backends, official engine, loading, benchmarks).

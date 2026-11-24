# James CyberTiel live trial after timing repair

Date:2026-11-07,23:46 onward. **Failed/incomplete; no upgrade or Doom completion.**

## Executed scope

The owner resumed the real James-TV objective. Live identity/power/foreground
checks passed at192.168.0.2, AFTDCT31 / G2Q18S000286007G, Awake/display ON,
RetroArch foreground. A fresh native CyberTiel Low worker
`ses_e468469c5ffeAJ1O2NgO9i45an` attempted ordinary gameplay with generic guidance,
not the already-completed neutral smoke. Its budget was6 minutes from first tool
call; the native runtime retained its900s upper bound. No other TV was used.

Runtime remained CPUgate/up23 + no-op-offload, ubatch128, batch512,8threads,
131072 context, Q8 target/draft caches, MTP3, original weights/projector/sampling.
All strict startup/live/RAM/commit/GPU/shared/paging/error guards remained. This
was one functional trial, not a matched throughput comparison. The manifest was
saved before controller/model launch; no installed profile/catalog was edited.

## Actual failures and observed behavior

The initial Code Mode call incorrectly used a quoted Python-like program and
failed parsing; the worker corrected it to JavaScript. Readiness/guidance,
controller connection and a180s stream then succeeded.

It next requested `source:video, screenshot_detail:balanced` twice. That option
combination is unsupported: video is already640x360 and requires `full` (default).
Again, this expected ValueError was masked as a generic tool failure. Changing
stream diagnostics did not fix the arguments. An explicitly requested balanced
screenshot subsequently succeeded. The worker inferred active gameplay from a
moving HUD/game frame without establishing that it had started a normal game;
attract-demo movement is not evidence of agent progress.

One200ms A-button probe was acknowledged by the atomic tool with
`OK neutral=true duration_ms=200`. The next inference stopped before an observed
control-model/progress result could be established. No first-stage completion or
verified ordinary new-game start was recorded. Parent later observed Doom's
menu with New Game focused; this is not completion evidence.

**Native stop:** `dedicated GPU headroom early-stop limit`. Device-wide dedicated
use reached19.010384GiB of19.984375GiB, leaving0.973991GiB versus the unchanged
1GiB reserve. Shared growth peaked113.710938MiB, below its sustained threshold;
minimum available RAM was10.65GiB and commit headroom25.94GiB. Do not call
this a shared-memory stop, memory exhaustion, driver fault or gameplay failure.
Adapter totals do not establish exclusive allocation ownership.

The guard stopped the model with backend/action/telemetry retirement confirmed
and no retirement error. Parent disconnected owned controls/video with confirmed
neutral/device destruction/closed transport. Model PID11932 was absent; the exact
owned controller23132 was retired, and8082/19082/19083 were clear. No automatic
model restart or repeat of this now-failed native configuration occurred.

## Retained latency evidence

The initial native prompt was16502 tokens:48.02262s prefill /343.63 prompt t/s,
followed by269 generated tokens at57.02t/s. One image-bearing turn later processed
a510-token image and generated3912 tokens over90.146s (43.39 raw generated t/s).
The following request grew to27911 total prompt tokens and included more510-token
image batches before the guard stop. These rates include reasoning; they are not
correct-code throughput, decision frequency, image-only latency or an accepted
speedup. The long vision/reasoning turn is a real action-latency cost, not hidden
by the subsecond tool ACK. No synchronized capture-to-action metric was recorded.

## Observation-contract repair completed after the failed run

`mcp/virtual_xbox/server.py` now describes the source/detail relationship directly
in the shared schema and observe tool description. Both observe and atomic input
use explicit MCP ToolError for incompatible options, stating the valid video
setting and rejecting the request before capture/input. No silent source fallback
or constraint relaxation. Generic guidance revision4 adds plain-JavaScript Code
Mode use, minimal returned tool results and the screenshot/video distinction;
no game-specific route/binding advice was added.

16 host checks passed, including MCP-handler invocation of both invalid-option
cases with assertions that no ADB/pad/capture was accessed. Only virtual_xbox MCP
was reloaded after owned cleanup. Live intentional invalid video/balanced input
then returned the exact actionable error, not an opaque exception. A corrected
video/full observation on the actual pinned James TV returned a640x360 live frame
(33 decoded frames, receiver age95ms; not game FPS/capture latency), without any
controller connected. The explicit15s private stream was stopped afterward.
This verifies the repair path, not another native gameplay run.

## Private evidence, preservation and next decision

Root:
`D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_234621_486733_james-repaired-tools-live-doom-trial\`.
It retains `manifest-predeclared.json`, launch/load/retirement receipts,
controller logs, and `worker-transcript-no-images.json` with arguments/results,
errors and pagination cursor. Image payloads were not duplicated in that transcript;
original session images/receipts remain private and unchanged.

Guard result/log root:
`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\2026-11-07_234638_390916_benchmark-cybertiel-UD-Q4_K_XL\`.
Keep its exact failure and native timing/telemetry evidence. No unique witness was
deleted. Installed profile/catalog hashes still match the plan's pinned originals.

Do not replay CPU23/noop native vision unchanged. A possible next distinct
memory-placement hypothesis is CPUgate/up24 +no-op-offload at ubatch128: the
same quantized gate/up pair for one more layer would remove another288MiB of
static GPU weights, against a measured~26.6MiB reserve shortfall. This is only
selected for validation, **not implemented/executed/promoted**. It may cost CPU
time/RAM and still fail vision-time allocations; keep every existing guard and
capability/quality gate. Alternatively investigate attributable image workspace
before any new inference; do not lower reserves to manufacture a pass.

Full native gameplay, useful screenshot-to-action improvements, sustained
resources and a correctness-qualified matched runtime comparison remain open.
No gameplay worker/model/controller is active; Doom remains on James.

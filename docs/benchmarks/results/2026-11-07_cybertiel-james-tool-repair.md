# James native CyberTiel trial: tool loop and verified repair

Date:2026-11-07. No gameplay completion or performance improvement established.

## Failure, not a gameplay pass

Owner reported repeated tool failures in worker
`ses_e4699f515ffeKDNZS4NVcf9L32` (`llamacpp/cybertiel-35b#low`). Parent interrupted
that exact session via the native session-interrupt API, released/disconnected
owned controls and stopped owned video. No physical pad or voice was affected.

Four failed fast-step calls were retained: one omitted required `buttons`; two
then supplied `buttons:[]` but requested `lease_ms:200, observe_after_ms:400`;
the next identical call was blocked by Hey Dummy's unchanged-action loop guard.
The400ms delay is invalid because a fast step observes **during** its200ms lease.
The server's ValueError was masked as `Error executing tool virtual_xbox_step`.
Restarting an expired stream did not repair this invalid argument relationship.
No successful gameplay step was recorded in that failed trial. Attract-mode game
animation and RetroArch `PLAYING` status are not agent navigation or completion.

## Narrow repair and evidence

Fire TV source `mcp/virtual_xbox/server.py` now documents required `buttons:[]`
and strictly shorter observation delay in both schema and tool description.
This expected cross-field rejection uses MCP **ToolError**, retaining the actual
constraint, no-input-sent statement and a valid correction instead of an opaque
unexpected exception. It still rejects the invalid request before acquiring a
pad, contacting ADB or sending input. Limits/watchdogs/leases were not relaxed.

Generic gameplay guidance revision3 adds these API constraints and requires
correcting a named argument once, reporting another failure rather than looping.
It supplies no game-specific route, binding or difficulty shortcut. Only the
project's virtual_xbox MCP was disconnected/reconnected after owned cleanup;
other MCPs, voice and device configuration were left intact.

Verification actually completed:

- 15 host checks passed, including invocation through the MCP handler: invalid
 timing returns the explicit actionable ToolError with no ADB/pad/frame access.
- Reloaded live MCP reproduced the original200/400 request once as an intentional
 no-input rejection; the exact useful error reached the client.
- Parent verified James at192.168.0.2, AFTDCT31 / G2Q18S000286007G, awake/display
 ON and foreground RetroArch. A neutral200/100 fast step returned ACK and a live
 frame; disconnect confirmed neutral, virtual-device destruction and closed
 transport. No movement/fire/menu input was used in this repair check.
- The **same native CyberTiel Low session** then completed a short repaired-tool
 smoke: current schema/guidance read, readiness/connect/private stream/observe,
 exactly one neutral200/100 fast step, ACK and fresh frame, neutral/disconnect.
 No tool error/retry occurred. Parent independently inspected its recorded calls,
 not only its final prose. ACK11.1ms and frame receiver age76.8ms are single
 tool observations, not inference latency, game FPS or useful-gameplay evidence.

Both native CPUgate/up23/no-op-offload loads kept context131072, Q8 target/draft
caches, MTP3, matched BF16 projector, eight threads, sampling and all strict
resource guards. The first was normally unloaded after interruption; the second
after smoke completion. Both guard reports show `bounded_inference_completed`,
backend/action/telemetry retirement and no retirement error. Owned controllers
18284 and8492 retired; no model process or8082/19082/19083 listener remained.
Installed profile/catalog hashes are unchanged. No failure was erased.

## Private receipts and limits

Under `D:\Codex\strata\benchmarks\2026-11-07\`:

- `2026-11-07_232250_889752_james-native-cpu23-noop-guarded-trial`: original
 launch/load/unload/retirement and `tool-loop-failure.json`. The latter SHA256 is
 `cbabe125a9f3806c534820d376021c3a3907a99e78e787a1e4544addb1e18815`.
- `2026-11-07_233430_185972_james-repaired-tool-native-smoke`: repaired check
 launch/load/unload/retirement and `worker-smoke-evidence.json`, retaining tool
 arguments/results/source hashes without copying image payloads or credentials.

This verifies the specific tool-error/recovery path, **not** full gameplay,
general tool competence, sustained resources, matched optimization or Doom
completion. Worker is finished and runtime unloaded; no background retry loop
remains. Doom stays on James; the Cube was not used. The unfinished A/B/B/A
host comparison remains separate and unexecuted.

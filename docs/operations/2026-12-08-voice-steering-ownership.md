# Voice steering ownership - 2026-12-08

Status: **open, not established**. A public source read at v2.4.3 shows the
voice tool picks the delivery mode itself (`args.delivery ?? "steer"`) and
forwards it explicitly to `session.prompt`. No delivery was observed on an
actual utterance, so no specific cause is established and no product rewrite is
justified. No microphone, provider or chat change was made.

## Question

For a voice-sent message, who decides that it steers into the running turn
instead of queueing: the sender/composer (the voice tool) or the server that
admits the prompt?

## Live host evidence (read-only)

Redacted excerpt from the general readback of the running host, both requests
exit 0:

```text
GET /api/info    exit 0    version = 2.4.3
GET /api/plugin  exit 0    id = tui-voice (match); no opencode-voice match
```

This is the host registry only: it does not establish exactly which client
behavior is installed and loaded, and it is not archive or config evidence.

## Public source read (v2.4.3)

File:
https://raw.githubusercontent.com/anomalyco/opencode/v2.4.3/packages/app/src/voice/tools.ts
(337 lines), read 2026-12-08. Exact lines:
https://github.com/anomalyco/opencode/blob/v2.4.3/packages/app/src/voice/tools.ts#L193-L221

In the `send_message` branch of `VoiceTools.execute`:

- **Line 193:** `const delivery = args.delivery ?? "steer"` - the sender sets
  its own default; a call that passes no `delivery` gets `steer`.
- **Line 200:** `if (delivery === "steer")` - a steer first asks the session to
  move blocking shells to the background, bounded at 1500 ms and tolerating
  failure. The nearby source comment ("... an idle session makes it a no-op")
  refers only to that background request: with an idle session there is
  nothing to move, but steering and prompt admission still run -
  `session.prompt` is called at line 221 either way.
- **Line 221:** `const result = await this.ctx.data.session.prompt(admission).then(`
  - the admission object carries `delivery` and the formatted handoff text, and
  the prompt call is explicit.

For this tag, the delivery mode of a voice `send_message` is therefore chosen
**sender-side before admission**, and the server receives an explicit
`delivery`. A server-side default is not needed to explain a steer from this
path.

## Sender/composer vs server timing

Two timing points could each affect what the user perceives, and neither is
established as a cause:

- **Sender/composer timing:** the voice tool fixes `delivery` when it builds
  the call. An idle session only makes the background blocking-shell request a
  no-op; the prompt is still admitted with `delivery`, so the effect depends on
  the session state at admission.
- **Server timing:** admission through `session.prompt` happens after
  composition; if a turn is running, the server decides how and when the
  admitted steer is applied relative to the current step.

Without watching delivery on an actual utterance, these remain possibilities,
not an explanation: no specific cause is established.

## Limits and non-changes

- No utterance was spoken or sent; delivery was not observed.
- **Minimum remaining observation:** on one actual utterance, record the
  `delivery` value sent, which sender component produced it, and the session's
  running state at that moment - without collecting transcript text.
- `docs/CURRENT-WORK.md` was not edited by this work; its version reference
  has been corrected separately.
- No microphone, provider or chat change was made.
- This record is text only. The project check
  `python -B scripts/checks/check_repository.py` runs through general on the
  final files; it was not run here.

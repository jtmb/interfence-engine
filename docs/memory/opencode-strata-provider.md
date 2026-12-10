---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"opencode-strata-provider","title":"OpenCode reaches the local controller through provider strata","tags":["opencode","provider","cybertiel","ornith"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["docs/operations/2026-12-05-cybertiel-native-allocation-d.md","HANDOFF.md"]}
---

Owner request, 2026-12-06: add CyberTiel, and then Ornith, to OpenCode ("just
cybertiel", then "and ornith"). OpenCode v2.4.3 now lists the local controller as
provider `strata` with exactly two models:

- `strata/cybertiel` -> catalog id `cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp`
- `strata/ornith` -> catalog id `ornith-1.5-9b-q8_0-llamacpp-pageable-b12177-msvc-greedy-draft`

The block lives in the tracked `~/.config/opencode/opencode.jsonc`; the API key is
not written there. It comes from the stored `strata` integration in the OpenCode
auth store (label `Strata local (LAN 8082)`), with an `{env:STRATA_API_KEY}`
fallback.

Two rules that cost a debugging cycle to learn:

- `modelID` must be the catalog id. The backend alias `cybertiel-35b` returns 404,
  because the controller resolves the model against `models.json` before it
  proxies the request.
- The controller binds `192.168.0.13:8082`, not loopback; `baseURL` must use the
  LAN address.

Verification path: `opencode reload`, then `opencode models` and
`opencode run --model strata/<model>`.

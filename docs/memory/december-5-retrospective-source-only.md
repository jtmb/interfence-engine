---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"december-5-retrospective-source-only","title":"The December 5 retrospective delivery is source-only","tags":["delivery","provenance","app"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["HANDOFF.md","docs/operations/2026-12-05-cybertiel-native-allocation-d.md"],"claims":[{"id":"accept-source-commits-not-executables","type":"decision","status":"active","scope":"december-5-retrospective-delivery","evidence":["HANDOFF.md","docs/operations/2026-12-05-cybertiel-native-allocation-d.md"]}]}
---

On 2026-12-06 the owner answered the interactive historical binary scope
question with **Keep source-only (Recommended)**. For the retrospective
December 5 delivery, accept `8e895dd` (D-drive migration) and `ef1badf` (app
rename and packaged launcher fix), together with the recorded December 5 app
build SHA-256:
`85AD8F79B907282F3C7BBD8AFC2192795E8E6834CFCAFB6D17B8FC86FEDD64D9`.

The fingerprint is historical evidence, not a binary delivery. Do not commit
either the app executable or its backup for this delivery. This decision is
not a general restriction on committing executables in future releases.

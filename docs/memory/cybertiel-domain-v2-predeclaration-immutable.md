---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"cybertiel-domain-v2-predeclaration-immutable","title":"Keep the November domain-v2 predeclaration immutable","tags":["cybertiel","benchmark","test"],"kind":"decision","updated":"2026-12-06","verified":"2026-12-06","sources":["scripts/checks/test_cybertiel_ubatch_screen.py","docs/operations/2026-12-06-cybertiel-frozen-ubatch-tests.md"],"claims":[{"id":"path-only-historical-test-skip","type":"decision","status":"active","scope":"cybertiel-benchmark","evidence":["scripts/checks/test_cybertiel_ubatch_screen.py","docs/operations/2026-12-06-cybertiel-frozen-ubatch-tests.md"]}]}
---

Do not rewrite the November 8 domain-v2 plan or request after a library move.
Skip only the 28 historical tests explicitly named in `HISTORICAL_DOMAIN_V2_TESTS`,
and only when the original plan, request, device observation, and installed
profile pins match and exactly the four moved path positions are the sole plan
difference: model and projector launch arguments, and model paths in `model`
and `verified_head`. On any other drift, leave tests enabled and preserve the
runner's refusal of a mismatched plan. Other tests keep running.

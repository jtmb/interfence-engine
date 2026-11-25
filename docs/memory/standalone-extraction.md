---
{"version":1,"scope":"repo","owner":"opencode-memory","id":"standalone-extraction","title":"Standalone extraction keeps the monorepo as upstream","tags":["repository","provenance","extraction"],"kind":"decision","updated":"2026-11-24","verified":"2026-11-24","sources":["docs/operations/2026-11-24-standalone-extraction.md","HANDOFF.md"]}
---

This repository is the working home of the engine component, extracted from
`jtmb/veyra-monorepo` `libs/interfence-engine` at commit `77dc53c86`
(2026-11-20). The monorepo copy was deliberately left in place: it is the
historical upstream and the recorded monorepo-only layout that `apps/veyra`
depends on. Do not delete it as part of routine engine work, and do not
recreate the retired pre-2026-11-15 standalone copies.

The extraction originally used a git-only copy, which silently dropped 72
source files that the component's whitelist `.gitignore` had excluded (C++
fixtures under `scripts/checks`, patch headers under `scripts/runtime/patches`,
and four upstream llama.cpp helpers). They were recovered from the monorepo
working tree on 2026-11-24. When re-extracting or comparing inventories,
verify against the working tree, not only `git ls-files`.

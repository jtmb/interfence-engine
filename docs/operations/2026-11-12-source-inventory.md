# Source and runtime inventory - 2026-11-12

## Answer

Consolidated on 2026-11-12. The monorepo now has a **baseline commit
b697f9c** with **4,161 tracked files**. It contains the working source, the
vendored native engine source, the runtime modules, profiles and catalog. Weights,
generated binaries/builds, credentials and raw benchmark evidence remain outside
by policy.

## What lives where

| Artifact | Location | Size / count | Git status |
| --- | --- | --- | --- |
| Monorepo source | `/home/brajam/repos/veyra-monorepo` | 4,161 tracked files | commit b697f9c |
| Strata source mirrors | `libs/strata-workbench/scripts/{runtime,checks,benchmarks}` | 1.4 / 1.4 / 0.4 MiB | tracked |
| Native patches/adapters | `libs/strata-workbench/scripts/runtime/patches` | 25 headers | tracked |
| Native fixtures/builders | `scripts/checks`, `scripts/runtime/build_*.py` | checkpoint/MTP/server/prompt-cache sources | tracked |
| Runtime engine source | `libs/strata-workbench/native/llama.cpp` | 3,225 files | tracked, tree-hashed |
| Workspace engine source | `libs/strata-workbench/native/workspace` | 3,285 files | tracked, tree-hashed |
| Restore tool | `scripts/runtime/restore_strata.py` | control + source + MSVC build | tracked |
| Snapshot verifier | `scripts/runtime/snapshot_deployment.py` | drift check / refresh | tracked |
| Live build trees | `D:\Codex\strata\model-console\...` | source + build outputs | deployment/build target |
| Runtime source snapshot | `libs/strata-workbench/deploy/runtime` | 25 Python modules + descriptor | tracked |
| Deployed runtime | `D:\Codex\strata\runtime\recovery-accounting-2026-11-10` | 488 KiB, 25 modules + DLLs | live deployment target |
| Profiles | `libs/strata-workbench/deploy/profiles` | 27 files | tracked |
| Live profiles | `D:\Codex\strata\profiles` | 27 files | deployment target |
| Catalog | `libs/strata-workbench/deploy/models.json` | 15 public + benchmark entries | tracked |
| Live catalog | `D:\Codex\strata\models.json` | 24 KiB | deployment target |
| Model weights | `F:\Strata-data\models` | 147 GiB | outside repo by policy |
| Receipts/benchmarks | `D:\Codex\strata\model-setup`, `...\benchmarks` | 39 setup roots + runs | outside repo by policy |

## Why this happened

- The native workspace is a copied llama.cpp tree, not a clone; it has no Git
  history of its own. The repository now vendors both trees and pins them by hash,
  so history is tracked here rather than on `D:`.
- Runtime deployment is intentionally separate from source and pinned by
  `D:\Codex\strata\runtime\controller-source.json`.
- `.gitignore` excludes binaries, weights, logs, databases, keys, build outputs
  and private runtime state. That is correct for weights/receipts, but it also
  means the monorepo cannot rebuild the engine from source alone.
- No baseline commit was ever made, so even the repository source has no history
  or rollback.

## What remains outside

- Model weights and vocab GGUFs (`F:`, and `native/.../models/*.gguf`).
- Generated DLLs, EXEs, libraries, build directories and caches.
- Credentials, DPAPI files, logs, databases and sessions.
- Raw benchmark/answer evidence and private run receipts under
  `D:\Codex\strata`; sanitized reports stay in `docs/benchmarks/results`.
- The live deployment itself (`D:\Codex\strata\runtime`, profiles, catalog).

## Next reproducibility step

`restore_strata.py` now recreates the control layer and stages the engine source,
and `snapshot_deployment.py --json` fails on drift between the snapshot and the
live install. The remaining gap is qualification: a rebuilt engine is a new
binary set, so it must be load-tested against the prompt-cache suite and guards
before it replaces the installed runtime. See
[the recovery matrix](2026-11-12-recovery.md).

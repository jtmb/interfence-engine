# Vendored native engine source

Snapshot of the patched llama.cpp tree used by the Strata runtime.

- Source: `D:\Codex\strata\model-console\native-workspace-v1\source`
- Imported: 2026-11-12
- Included: source, headers, CMake, tools, tests, docs and vendored dependencies
- Excluded: model weights/vocab GGUFs, build directories, DLLs/EXEs/libs, caches, temporary files
- Local patches/adapters live in `../scripts/runtime/patches/` and are applied by the
  `scripts/runtime/build_*_native.py` builders.

The tree is a snapshot, not a Git clone. Historical upstream provenance remains in
`docs/history/` and the retained build receipts.

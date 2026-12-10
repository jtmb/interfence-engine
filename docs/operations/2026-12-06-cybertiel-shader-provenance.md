# CyberTiel cold-boundary shader provenance

**The shader source was recovered and the candidate was rebuilt. The card
remains open pending live qualification of the candidate.** The candidate is
still `UNQUALIFIED_NOT_INSTALLED`. This updates the attribution in the
December 5 rebuild record.

The shipped Windows x64 Vulkan library matches the official
[llama.cpp b11988 release](https://github.com/ggml-org/llama.cpp/releases/tag/b11988),
SHA-256 `c8964471bcaf71ef36fa5c0c04a6636e0c2cd987da87397521d8ab93fc2db57a`.
The release tag resolves to `abb76ab380c7f3f731e365a859fb4cc64e939bb8`.
Under `ggml/src/ggml-vulkan/vulkan-shaders/`, the preserved release archive,
the expert-stream build tree and the vendored tree have the same 194 regular
files by name and SHA-256: 162 `.comp` files, 30 `.glsl` files, and two build
files (`CMakeLists.txt` and `vulkan-shaders-gen.cpp`). The `.comp` count
includes the seven files inside `feature-tests/`; the directory itself is
excluded. The parent `ggml-vulkan/CMakeLists.txt` also matches and is outside
that count. See `artifacts/checks/cybertiel-shader-source-inventory.log`.

The failed patch did not show that the source revision was different. It
cut bytecode using lengths from the new build without identifying exact
boundaries in the old one. There were 32 replacement names but only seven
starting offsets; 19 shared one offset, and 21 slices failed a complete
instruction-length walk. The patch receipt proved only that the slices
occurred in the original library. Vulkan rejected the result. Do not replay
that patch.

The [release workflow](https://github.com/ggml-org/llama.cpp/blob/abb76ab380c7f3f731e365a859fb4cc64e939bb8/.github/workflows/release.yml#L1104-L1190)
pins SDK 1.4.357.0 on Windows 2025. The failed build used 1.4.363 headers
and a different local build configuration. The official
[Windows SDK package](https://sdk.lunarg.com/sdk/download/1.4.357.0/windows/vulkansdk-windows-X64-1.4.357.0.exe)
was verified against its published hash and read as archive data without
installing it. The extracted compiler's SHA-256 is
`f8c97ee2c8bfcd31da87b602622c6e742389f98a83693b504cf538de4c75d3fa`; it
reports Shaderc v2026.3, SPIRV-Tools `b707790a` and glslang `168d452a`.

All seven feature probes and 155 shader-source invocations per compiler
exited 0. Using the same generator, feature flags and source, every one
of the 1,575 named modules built with the release compiler occurs as exact
bytes in the official DLL's read-only data section. The later compiler
matches 1,543; none of its 32 changed byte sequences occurs in the official
DLL. Instruction lengths were checked end to end. The names come from the
generated C++ output; byte matches do not establish DLL symbol locations.
Command results and changed hashes are in
`artifacts/checks/sdk357-shaders-ses_db4c98056ffeb5wPsV50e7Fpn0.log`.

## Source baselines and offline rebuild

Relative to exact b11988, the vendored `ggml-vulkan-types.h` and
`ggml-vulkan.cpp` contain pre-existing pageable-memory changes. The preserved
expert-stream build tree matches b11988 on those two files, and the candidate
retained the preserved versions.

Relative to the 3,113-file preserved expert-stream source tree, the candidate
build staged exactly three paths: it changed `ggml-vulkan-buffers.cpp` and
added `host-commit-admission.hpp` for host-memory admission, and changed
`common/speculative.cpp` for the cold-boundary reset. The build log records
the staged hashes (`6149d526…`, `a6983837…` and `27e4e7b3…`, respectively).

The bounded Windows build exited 0 after shortening its scratch path. It
rebuilt the Vulkan and common libraries and copied nine pinned unchanged
members. All 11 files (69,514,752 bytes) match their recorded sizes and
hashes. The SHA-256 of `UNQUALIFIED-evidence.json` is
`f3af25cd45c13cf3417587375f01da0b76e398ce290adf14945612f6062daa10`;
it is deliberately not an installation manifest.

| Rebuilt member | SHA-256 |
|---|---|
| `ggml-vulkan.dll` | `b8badfcda3f155b8d3ee56040f4edabe841d8a5f9da6379cd4a2ec909bdbe823` |
| `llama-common.dll` | `72e093f6661e1810ad95527e0a95fde481e88955901900dbc7fed50442550406` |

Static imports resolve, including 255 named imports from the preserved server.
The common library exports differ overall and the build excluded HTTPS.
Both CPU fixtures passed. Exact commands, the first build failure, and the
successful retry are in
`artifacts/checks/sdk357-cold-ses_db4c98056ffeb5wPsV50e7Fpn0.log`.

## Offline check of the shader bytes

`artifacts/shader-provenance/verify_saved_evidence.py` independently checked
all **1,575 named outputs**. It read the per-name lengths, SHA-256 values and
read-only section offsets from the captured build log, then re-hashed the
official DLL's bytes, compared the candidate bytes and recounted exact
occurrences in both files. In each DLL, 1,341 names match once and 234 names
match twice (1,458 distinct byte sequences across all names). The
single-occurrence matches have the same physical order in both DLLs. The
build log supplies the name-to-byte mapping; the recheck does not rerun the
compiler or identify the DLL symbols for duplicate byte sequences.

For all 32 changed names, the release compiler's bytes are in both the
official and candidate DLLs, and the newer compiler's bytes occur in the
installed admission-only DLL and nowhere in the official DLL. Both versions
of each module pass an instruction-length walk of the complete SPIR-V shader
bytecode. The newer compiler emits 408,184 words and 99,242 instructions in
these 32 outputs, versus 408,687 words and 99,387 instructions for the release
compiler. Fourteen pairs differ in contents while keeping the same length.

Set `STRATA_ROOT` to the directory containing `native-allocation/` and
`model-console/`. The script finds the saved candidate and logs under the
repository's artifact root (or `INTERFENCE_ARTIFACT_ROOT` if set).
`SPIRV_CORE_GRAMMAR` can point to Khronos SPIRV-Headers'
`Include/spirv/unified1/spirv.core.grammar.json` from a Vulkan SDK to label
the instruction numbers. The recheck passed with that variable unset.
See `artifacts/checks/cybertiel-shader-provenance-verify.log` and
`artifacts/shader-provenance/saved-evidence-receipt.json`.

## Reset present in the binary; live qualification still open

The reset is host code in `common/speculative.cpp`. The CPU fixture runs the
input-row block from source. Static disassembly of the candidate
`llama-common.dll` also confirms that the exported MTP `process` method
contains the reset: at image-relative addresses `0x205B3F` and `0x205B45`
the code checks that the token is the sequence's first in the batch and
that its position is zero. The call at `0x205B99` zeroes the pending hidden
row through the imported `memset` before passing it to `set_embd_state`. See
`artifacts/checks/cybertiel-cold-boundary-disassembly.log`. This proves the
reset is present in the binary. Whether it runs on the second request
remains untested on the candidate.

A separately approved model-free Vulkan probe could create and destroy the
32 hash-identified shader modules and record each `vkCreateShaderModule`
result. It would check how the driver handles those bytes without running a
pipeline, loading a model, or reaching the host reset. No such probe was run.

**Card `mxbfry0w-12-tp8e6m` remains OPEN.** The fix was recovered and rebuilt,
so the clause allowing a documented decision that it cannot be recovered
does not apply. The December 6 live 8K-then-12K control ran on the installed
admission-only profile; it does not qualify the candidate. The control is
recorded in `2026-12-06-cybertiel-frozen-8k-live-control.md`. Earlier port and
model observations were transient and were not captured in this provenance
record. This offline recheck makes no claim about current controller, model,
or idle state.

The outstanding acceptance check is a matched fresh-load 8K-then-12K test
that shows the reset active on the candidate's second request. It requires
explicit owner authority for a GPU model load at an idle boundary, with the
candidate staged in a separate scratch runtime and the installed fallback
preserved.

## Installed bundle and repository checks

The installed admission-only `runtime-bundle.json` re-hashed to
`b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9`.
`Get-FileHash -Algorithm SHA256` read every installed runtime file and
matched all 11 against the digests in that pinned baseline manifest.
See `artifacts/checks/cybertiel-installed-bundle-sha256.log` for the file
hashes and comparison.

`python -B scripts/checks/check_repository.py` exited `0`. The actual process
exit code (`$LASTEXITCODE`) and command output are saved in
`artifacts/checks/cybertiel-shader-provenance-check-repository.log`.

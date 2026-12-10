# 2026-12-05 - CyberTiel native allocation bundle moved to D:, model retirement, app rename

Owner instruction: start the app and load CyberTiel; delete Qwopus3.8 27B Coder
Flash and both Strata Coder IQ1_M entries (library and weights); "we don't use H
anymore"; the app is called Interfence Engine.

## What was wrong

The CyberTiel profile pinned a private Vulkan/CPU allocation bundle through
`native_allocation` (`vulkan-admission-mtp-cold-boundary-v1`). Its manifest lived
at `H:\AgentArtifacts\projects\veyra\tests\2026-11-14-cybertiel-adaptive\native-commit-v1\cold-boundary-v1\runtime-bundle.json`.
That H: tree is gone, so `POST /v1/load` failed in about one second with a 503
whose controller `last_error` was `FileNotFoundError`. No model was loaded.

## Rebuilt bundle (admission-only, no H: paths)

Installed at `D:\Codex\strata\native-allocation\mtp-cold-boundary-v1`:

- `runtime-bundle.json` - sha256
  `b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9`
- `runtime\` - the eleven pinned members of the expert-stream runtime. Exactly one
  differs from the shipped set: `ggml-vulkan.dll`, sha256
  `e2544679e778277ec2fe0530909445548b64db5b659729d3ad80dca009813f91`, built from the
  preserved baseline source with the host-commit-admission patch
  (`STRATA_VK_HOST_COMMIT_ADMISSION`), MSVC 19.44.35207 x64 Release, Ninja,
  `GGML_VULKAN=ON`, `GGML_CPU=OFF`, portable Vulkan SDK
  `D:\Codex\strata\model-setup\2026-11-10-native-workspace-v1\portable`.
  `llama-common.dll` and the other nine members are byte-identical copies of the
  shipped runtime.
- Receipts, gate logs, the verification scripts and a rebuild README stay under
  `D:\Codex\strata\native-allocation\build` and `...\build-receipts`. The 1.34 GB
  compiler trees were removed after install; `build\README.md` records the exact
  rebuild steps.

Builds were made from two copies of the preserved expert-stream source
(`D:\Codex\strata\model-console\expert-stream-pageable-build\source`, 3,113 files,
175,254,183 B): `source-baseline` (pristine) and `source-cold` (the two admission
files plus the cold-boundary `speculative.cpp`). The diff between the two trees is
exactly those three files (149 insertions, 1 deletion).

### Why the adapter is admission-only, not cold-boundary

The profile used to pin `vulkan-admission-mtp-cold-boundary-v1`, which changes two
DLLs: `ggml-vulkan.dll` (admission) and `llama-common.dll` (cold-boundary MTP
input-row reset). Rebuilding both was attempted and failed one rung short:

1. A rebuild of `ggml-vulkan` from the preserved source reproduces 1,543 of the
   shipped DLL's 1,575 shader arrays byte-for-byte; 32 differ.
2. The shipped DLL's bytes for those 32 are not a drop-in replacement: slicing
   them out of the shipped file produced modules that overrun their own
   instruction stream (19 of 32), and a real load failed with
   `ggml_vulkan: shader module creation failed for flash_attn_f32_f16_aligned_cm1:
   vk::Device::createShaderModule: ErrorInitializationFailed`. The shipped runtime
   was built from a different shader source revision, so its SPIR-V does not match
   this host code.
3. The rebuilt DLL was restored to its own compiled shaders (which load and
   answer), and the bundle ships the admission adapter only. The manifest records
   this in `shader_note` and makes no shader byte-identity claim.

**Consequence:** the cold-boundary MTP prefill fix is not active in this bundle;
`llama-common.dll` is the shipped stock member. MTP itself (depth 3) and the rest
of the recipe are unchanged. Restoring the cold fix needs the shader source
revision that produced the shipped `ggml-vulkan.dll`, which is not on this machine.

The failed load left a fail-closed admission marker. It was reviewed and archived
byte-for-byte as `admission-retired-on-retry.json`, with the cause and the fix in
`admission-retry-review.json` beside it, before one fresh load was attempted.

### CPU gates

- `scripts/checks/host_commit_admission_test.cpp` compiled against the rebuilt
  header and passed: `host_commit_admission_policy_passed refusals=14
  admitted_bursts=14`.
- `scripts/checks/test_mtp_cold_boundary.py` passed (1 test, CPU-only input-row
  block). It validates the source delta only; the cold `llama-common.dll` it
  describes is not part of the installed bundle.
- Receipts: `build\gates\host_commit_admission.json`,
  `build\gates\mtp_cold_boundary.json`, `build\gates\cpu-gates.json`.

`native_allocation_runtime.verified_bundle()` accepted the finished bundle with
`changed == {ggml-vulkan.dll}`.

## Runtime change (D: instead of H:)

`native_allocation_runtime.py` no longer hard-codes the H: root:

```python
OWNED_ROOT = Path(os.environ.get("STRATA_NATIVE_ALLOCATION_ROOT")
                  or r"D:\Codex\strata\native-allocation")
```

The deployed controller source moved to
`D:\Codex\strata\runtime\cybertiel-native-allocation-d-2026-12-05` (26 modules,
same owner string) and `runtime\controller-source.json` now pins the new directory
and hashes; `start_runtime.py` verified them on start. `snapshot_deployment.py`
selects the dated directory. The restore tests read `runtime_directory` from the
manifest. A normal snapshot check reports drift without rewriting metadata;
only `--write` refreshes it.

The CyberTiel profile
(`profiles\cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-adaptive-cold-mtp-v3.json`,
sha256 `d4f491e38431178622573a67a87344b6ae8490d65e9c91dbf83242d753d39d39`) points at
the D: manifest with adapter `vulkan-host-commit-admission-v1`, and `models.json`
carries the new `profile_sha256`. Weights, context (131072), Q8 KV cache, MTP,
thinking and the CPU16/u256/MTP3/threads10 placement are unchanged.

## Model retirement

Owner chose "remove from library and delete weights". 21 files,
102,675,188,436 B (95.62 GB) removed; F: free space 432.55 GB to 528.18 GB.
Evidence: `D:\Codex\strata\evidence\2026-12-05-model-retirement-owopus-coder.json`.
Catalog backup: `D:\Codex\strata\models.json.before-retire-owopus-coder-20261205`.

- `qwopus3.8-27b-coder-flash-q4km-mtp-llamacpp` - entry and
  `F:\Strata-data\models\Jackrong\Qwopus3.8-27B-Coder-Flash-GGUF` (16,031.9 MB).
- `qwen3.8-flash-next-coder-iq1_m` and
  `qwen3.8-flash-next-coder-iq1_m-huihui-uncensored` - two entries sharing one
  asset set: `F:\Strata-data\models\coder-IQ1_M` (two GGUF shards),
  `F:\Strata-data\packs\coder-iq1_m`, `F:\Strata-data\mtp\rt` and
  the user-local `expert-profile-coder.bin`.
- Retained unregistered recipes: the three profile files, because
  `strata-coder-uncensored-latest.json` is also the launcher host/port config.
  `open-code-strata.ps1` now points at the CyberTiel profile and the catalog id
  `cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp` (the controller rejects the backend
  alias `cybertiel-35b` with 404).
- `models.json` default model is now `cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp`
  (12 entries remain).

## Runtime verification (2026-12-06 00:30)

`strata-latest.ps1 -Action Start -Model cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp`
returned `ready` in 46.0 s wall (native health at 38.438 s). Controller status:
`loaded`, `loaded_model` CyberTiel, `last_error` null, guard state `ready`,
managed profile `cpu16-u256-mtp3-t10-cache-adaptive-v1`,
`native_runtime_adapter` and `native_allocation_admission.adapter`
`vulkan-host-commit-admission-v1` with the unchanged 200 MB commit floor and
margin, allocation policy `mmap` (file-backed, no private weight copies).

One chat completion with the catalog id returned `CyberTiel ready.` in 4.3 s
(199 prompt tokens, 25 completion tokens, reasoning present).

The app was rebuilt, installed to `D:\Codex\strata\interfence-engine`, and opened
against the live controller: window title "Interfence Engine", Model server
showing `Loaded - CyberTiel35B-A3B`, 131,072 context, KV Q8_0/Q8_0, MTP depth 3,
10 CPU threads, and a Model library listing only the remaining local models (the
retired three are gone). The install receipts `delivery.json` and
`ui-receipt.json` were rewritten with the new hash and title.

## App rename

Display name is now "Interfence Engine": the window title and the header label in
the native app, plus both READMEs. The executable and install folder keep the
`interfence-engine` name because the app resolves its settings, control scripts and
`D:\Codex\strata\interfence-engine` paths from it. Rebuilt with `./build.ps1`;
`app\interfence-engine.exe` sha256
`85AD8F79B907282F3C7BBD8AFC2192795E8E6834CFCAFB6D17B8FC86FEDD64D9`.

**Defect fixed at cause:** `build.ps1` packaged the repository-root
`strata-latest.ps1` (a 158-byte forwarding stub that resolves
`scripts\runtime\strata-latest.ps1` relative to the package, where it does not
exist) instead of the real 11,384-byte guarded launcher. Any packaged app whose
controller was offline would fail its "Start controller" path. `build.ps1` now
copies `scripts\runtime\strata-latest.ps1`.

## OpenCode integration (2026-12-06)

OpenCode v2.4.3 lists the local controller as provider `strata`, with exactly two
models and nothing else:

- `strata/cybertiel` -> catalog id `cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp`
- `strata/ornith` -> catalog id `ornith-1.5-9b-q8_0-llamacpp-pageable-b12177-msvc-greedy-draft`

The block lives in `~/.config/opencode/opencode.jsonc` (backup
`opencode.jsonc.bak-pre-strata-20261206`):

```json
"strata": {
  "name": "Strata (local)",
  "env": ["STRATA_API_KEY"],
  "package": "@opencode/ai/providers/openai-compatible",
  "settings": {
    "baseURL": "http://<controller-host>:8082/v1",
    "apiKey": "{env:STRATA_API_KEY}",
    "transport": "http"
  },
  "models": { "cybertiel": { ... }, "ornith": { ... } }
}
```

`modelID` must be the catalog id. The backend alias `cybertiel-35b` is rejected by
the controller with 404, because the controller resolves models against the
catalog before proxying.

Credentials come from the stored `strata` integration in the OpenCode auth store
(`credential.integration_id = 'strata'`, label `Strata local (LAN 8082)`); the
`STRATA_API_KEY` template is only a fallback. No key is written into the config
file, which is tracked by the `~/.config/opencode` git repository.

Verified through the CLI after `opencode reload`:

- `opencode models` lists `strata/cybertiel` and `strata/ornith`.
- `opencode run --model strata/cybertiel "..."` answered `local model online`.
- `opencode run --model strata/ornith "..."` answered `ornith online` (34 s,
  including the controller's model switch).
- Switching back to CyberTiel answered again and left it loaded.

## Limits

- The bundle is `built_not_model_qualified`: no benchmark or quality run was made,
  so it makes no speed or quality claim. Benchmarks remain paused.
- The cold-boundary MTP prefill fix is not active (see above).
- Interactive memory guards are unchanged (200 MB RAM/commit defaults); benchmark
  guards and the no-promotion rule are unchanged.
- Paused benchmark profiles still pin H: manifests and stay unloadable until they
  are migrated to D:.

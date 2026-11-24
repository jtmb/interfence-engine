> **Superseded 2026-11-13.** The installed OpenCode entry now uses
> `cpu16-u256-mtp3-t10-cache-v1` at 70-73 tok/s decode with the15K prompt cache
> (24.347 s cold ->0.073 s warm). The2022 AMD driver was the regression cause;
> see `2026-11-13-70tps-driver-recovery.md`. This file is retained as history.

# CyberTiel OpenCode integration — 2026-11-08

**Usable in Ubuntu and Kali as `llamacpp/cybertiel-35b`, using the qualified
GPU-vision fallback. The74.03TPS host-screen profile failed native multi-turn
VRAM admission and is NOT the selected interactive profile.**

The owner authorized reversible managed integration and actual native chat/tool
checks. No quantization, expert, context or cache reduction was authorized or made.

## Installed selection and preservation

- Catalog8082 keeps the same alias/native ID and every other entry/default byte.
  Only CyberTiel's profile path/hash changed.
- Selected:`D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-gpu-vision.json`:
  CPU26 gate/up, all down/head GPU, integrated MTP3, ReBAR, pageable CPU workspace,
  batch512/ubatch512, threads16/12, original BF16 encoder on GPU. Its previously
  matched host screen measured59.85TPS; this integration does not remeasure TPS.
- Staged but rejected for native default:
  `cybertiel35b-q4xl-mtp-fast.json`, CPU16/MTP2/CPU vision. Original74.03TPS
  benchmark evidence remains valid for its frozen host screen, not broad native use.
- Original `cybertiel35b-q4xl-mtp-guarded.json` remains byte-for-byte unchanged,
  SHA256 `05fbc3caab6f785acec1d6432b7833847bb3df6d95d47036bd3b40f155210a3f`.
- Both staged profiles retain UD-Q4_K_XL, every expert,131072 configured capacity,
  Q8 target/draft caches and the pinned model/projector/runtime files. Strict
  memory policy carries forward:8GiB startup RAM/commit,5GiB live stop,4GiB hard
  floors,1GiB dedicated-GPU reserve, shared growth/paging/error/ownership checks.
  Interactive lifetime is not capped at the benchmark's180-second callback bound.
- The installed Windows launcher now honors a hash-verified source deployment at
  `D:\Codex\strata\runtime\cybertiel-2026-11-08`; only twelve small Python runtime
  files were deployed, no weights/builds/binaries. Older Windows source was not
  overwritten; its narrow `start_runtime.py` bridge has an exact before backup.
  The descriptor is `runtime\controller-source.json`. Existing owned launchers,
  controller queue, private19082, protected credentials and300s idle policy remain.

Recovery receipts and exact catalog/launcher before bytes are in the deployment
directory. The source deployment remains a live runtime dependency, not scratch.

## Real native outcomes

| Client/profile | Actual result |
| --- | --- |
| Ubuntu2.2.5 /CPU16 fast |Passed native read→edit→shell tests→marker reply, four controller requests; positive unload |
| Kali2.2.2 /initial credential |HTTP401 before inference; old local-provider key was stale |
| Kali /CPU16 fast after credential repair |Three actual reads completed; next turn stopped at dedicated-GPU reserve; reject interactive promotion |
| Kali /CPU26 GPU-vision |Passed actual read/edit/shell tests and marker reply, four controller requests; saved session reopened and terminal success verified; positive unload |
| Ubuntu /CPU26 GPU-vision |Passed actual read/edit/shell tests and marker reply, four controller requests; positive unload |
| GPU-vision cancellation/retry |Closed only owned stream after8 content chunks; activity released; next request naturally returned exact recovery reply; positive unload |

The failed fast native run reached20,420,063,232bytes dedicated GPU, approximately
34.1MiB below the required reserve. It was retired, not retried unchanged, and no
guard was weakened. The successful Kali fallback peaked18,567,630,848bytes;
all backend/action/telemetry workers positively retired. Fast selection is blocked
by the deployment helper until repair/requalification, rather than advertised as
a reliable74TPS coding profile.

Kali's current Windows-protected key was imported through native stdin and its new
credential explicitly activated. Native import preserves existing IDs rather than
updating them, so a new entry was needed; the stale credential remains available,
and all other providers were untouched. No key was logged, placed in config/argv,
or sent outside the existing local controller. The helper now accepts opaque
bearer tokens as well as hex while rejecting whitespace/header injection.

One Kali receipt write hit Windows' default non-UTF-8 encoding **after the native
workflow succeeded**. Its original error receipt remains. Saved native messages,
terminal `succeeded`, actual edit/shell outputs and independent tests recovered the
proof into a separate receipt; the model request was not repeated for reassurance.
The verifier now writes logs explicitly as UTF-8 and checks shell execution by tool
name, not a test-output phrase that could merely occur in a source-file read.

## Use and recovery

Open OpenCode normally and select `llamacpp/cybertiel-35b` with `/models`, or run:

```bash
opencode run --model llamacpp/cybertiel-35b 'Your coding request'
```

The existing Windows controller launcher is retained. If it is stopped, run
`strata-latest.ps1 -Action Serve` from the Windows workbench first. Final state is
controller available, CyberTiel selected, model unloaded; the first request loads
it automatically. No OpenCode restart or change to other providers/defaults needed.

With the installed Windows Python and D:-scoped TEMP/TMP/TMPDIR:

```powershell
# Checks artifacts/profiles only; no model or controller started.
& $py -B scripts/runtime/promote_cybertiel.py
# After the owned controller is stopped, restore the untouched original selection:
& $py -B scripts/runtime/promote_cybertiel.py --select original
# Or select the native-qualified GPU-vision profile:
& $py -B scripts/runtime/promote_cybertiel.py --select gpu-vision
```

Restoration changes only CyberTiel's catalog spans; unrelated later catalog edits
are preserved. Do not overwrite the whole catalog with its old backup. For a full
source rollback, stop the owned controller, verify original launcher/descriptor
ownership, then restore the exact launcher backup and retire its descriptor; do
not delete the source deployment while referenced by a running controller.

## Evidence and limits

Private root:`D:\Codex\strata\benchmarks\2026-11-08\`:

- `2026-11-08_115106_8ff0f8_cybertiel-opencode-ubuntu\acceptance.json` (fast pass).
- `2026-11-08_115458_c4049f_cybertiel-opencode-kali\acceptance.json` (fast VRAM failure).
- `2026-11-08_115738_76da05_cybertiel-opencode-kali-gpu-vision\acceptance-recovered.json`.
- `2026-11-08_120018_d196a8_cybertiel-opencode-ubuntu-gpu-vision\acceptance.json`.
- Deployment directory:`cancellation-recovery.json`, profile selection/source hashes,
  original catalog/launcher and secret-free Kali credential-repair receipt.

Focused managed-profile/guard/retirement/credential checks passed. Python and
PowerShell syntax checks passed; the repository checker still reports17 existing
broken links into the absent sibling plugin checkout. These are not a runtime
pass and were not silently removed. No plugin implementation was changed.

Remaining limits:occupied-near128K and broad model/image quality are not qualified;
131072 is configured capacity. Reuse the unchanged matched image evidence rather
than repeating it. The required Codex in-app Monitor browser tool is unavailable
in this harness, so visible Monitor readiness is **not claimed**; no alternative
browser or desktop input was used. Native chat/tool functionality is proven
independently. No TV, microphone, driver, clock, pagefile or unrelated workload
was operated. No commit/push was made.

Final authenticated status and process inventory confirm controller available,
`loaded:false`, zero in-flight work, no model processes and no managed admission
marker (`final-readiness.json`). The twelve deployed source hashes and untouched
original profile were rechecked; reversing only the two CyberTiel catalog spans
reconstructs the exact original catalog without writing it.

Cleanup exception:`111,003,904`bytes of extracted Bun libraries in six owned native
fixture `tmp` directories were retained after a Windows shape/type safety check
failed before deletion. Neither distro had an active reference, but the failed
check protects those exact targets; no alternate deletion was attempted. Source,
sessions and all unique success/failure evidence remain intact. Exact paths and
bytes are in `scratch-cleanup-exception.json`; this is not a model-process leak.

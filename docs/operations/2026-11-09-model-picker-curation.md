# Model-picker curation:45 available profiles to seven

## Delivered

The owner's reported45 available models were **six ordinary profiles plus39
Ornith tuning profiles sharing the same Q8_0 file**, not45 downloads. The agent's
test registration caused this clutter.

Exactly38 verified Ornith test variants moved from the public`models` catalog
map into an unadvertised`benchmark_models` map. The existing interactive Ornith
profile remains public as **Ornith 1.5 9B · Q8_0**. Its runtime settings and file
hash are unchanged; this is display curation, not performance/quality promotion.
No weights, profile files, failures or benchmark evidence were deleted.

All six unrelated native profiles, the original catalog default, larger models,
LM Studio originals/settings, credentials and ordinary OpenCode aliases remain
unchanged. Retirement of the other owned9B asset is still gated on replacement
acceptance; hiding duplicate test profiles does not satisfy that separate request.

## Routing and verification

- Authenticated`GET /v1/models`: **seven profiles, exactly one Ornith**.
- Native offline loader's public-map/owned-library filtering: the same seven IDs.
- Native app already refreshes the public map every two seconds; no rebuild.
- Explicit benchmark IDs remain authenticated, serialized and subject to the
  same owned-library/resource admission; they are absent from public discovery.
- Future benchmark staging appends only to`benchmark_models`, avoiding a repeat
  of the clutter. Profile files and their precise settings remain available for
  evidence inspection and deliberately changed experiments.
- Curation ended connected, idle/unloaded, zero in-flight requests; it performed
  no inference or speed experiment and made no100+/120TPS claim.

CPU-only verification passed147 tests with one deliberate real-ownership skip
(148 scheduled). Repository checks passed96 Python files,20 skills and22
PowerShell files. These are source/policy checks, not model-quality acceptance.

## Deployment and recovery evidence

Current16-file controller deployment:
`D:\Codex\strata\runtime\catalog-curation-2026-11-09`.
Only`model_controller.py` changed in that runtime deployment. The prior descriptor
and every source deployment remain preserved; activation refused pre-existing
loaded models or requests and restarted only the verified idle controller.

Private receipts under
`D:\Codex\strata\model-setup\2026-11-09-agentic9b\catalog-curation-v1` contain
the exact original catalog, before/after hashes,38 moved IDs, CPU verification,
activation and live/offline verification. The public map still contains eight
excluded LM Studio registrations for preservation:15 map entries yield seven
admitted native profiles. This does not reintroduce LM Studio into the picker.

GPU-only optimization may continue under the owner's unchanged workload boundary.
The [parity investigation](../benchmarks/results/2026-11-09_ornith9b-lmstudio-gpu-parity.md)
remains the prior performance ledger; no spent trial is authorized for unchanged
replay by this curation. All protected scratch targets and original failures stay
in place. No commit, push or publication occurred.

# Native workspace measurement and guarded reclamation — 2026-11-10

> Later [paired host-commit and six-second baseline observations](2026-11-11-host-commit-delayed-release.md)
> show delayed GGML private-charge reductions that one-second checks missed.
> Earlier raw flush-causality claims are superseded; no meaningful live-model
> host-resource treatment is qualified. Version5 below is the original measurement,
> not the current isolated candidatev8; no candidate is promoted.

## Decision

**Do not promote this native candidate as the ejection/commit fix.** The new
side-by-side Vulkan adapter measures and can safely release rebuildable workspace,
but the measured retained workspace is too small to explain this run's commitment.
Ordinary routing, original native binaries, catalog bytes and the installed
recovery-accounting controller were restored. All212 protected hashes match.

The real-model diagnostic completed two independently correct, naturally stopped
replies, then positively unloaded/retired. It is **not** sustained real-work
acceptance, a matched performance comparison or completion of the replaced goal.

## What was implemented

The pinned native source is copied into the declared owned stage; originals are
never patched in place. Only the candidate Vulkan DLL changes. The original server,
loader, CPU library, weights, projector, model arguments, context131072, KV/MTP,
placement, threads and sampling remain unchanged. Shader source is unchanged, but
a newly compiled backend is not presumed performance/numerically equivalent.

- `patches/native_workspace_policy.hpp`: backend-independent pressure/cooldown
  decisions and exclusive-ownership release contract.
- `patches/native_workspace_vulkan.hpp`: exact retained allocation bytes, native
  memory-type/heap/flags/import ownership and Windows `PrivateUsage`/host commit
  readings; explicit opt-in `measure` or `adaptive` operation, disabled by default.
- Hook after backend synchronization **and** graph cleanup, not full backend
  cleanup. Only x/y/split-K/partial scratch and context/device staging are eligible.
  Device-staging access shares the existing device mutex with synchronous I/O.
  Imported/shared buffers are refused. Required sizes/conversion caches and cached
  descriptor bindings are reset so normal execution rebuilds workspace.
- Weights, KV/recurrent state, fences, descriptor pools and command pools are not
  released. No `ggml_vk_cleanup`, process working-set trim or model unload is used
  as a native reclamation operation.
- Explicit private native API for a serialized owned fixture; no external pointer
  reinterpretation into an installed DLL. Diagnostics are bounded per context.
- `native_workspace_runtime.py`: explicit native adapter validates a SHA-pinned
  side-by-side bundle; only Vulkan may differ. It restores the exact original
  recipe for the existing model adapter's checks. A private selector changes only
  the routing alias, native path and opt-in native policy, not model settings.
  Unknown modes/bundles, extra libraries, recipe changes and benchmark overrides
  fail closed. No generic model-name/inventory branch was added.

The private adaptive target was explicitly2GiB RAM/commit headroom,16MiB minimum
workspace and2s trim cooldown. These are proactive targets, not emergency limits
or reserved memory. Existing200MB emergencies and exact process/worker retirement
remained in force. This candidate was **not** enabled for ordinary profiles.

## Actual measurement

### Synthetic native buffers

Three padded-matrix rounds exercised non-transposed, noncontiguous x/y conversion
scratch and staging. Each round released four actual allocations, rebuilt them on
the next graph, preserved both persistent input arrays byte-for-byte, matched the
entire pre-trim output, and passed64 independent binary-rational CPU-reference
checks (192 total).

| Round | Exact retained bytes before | After native release | Private before / immediate after /1s later |
| --- | ---: | ---: | --- |
| 0 | 21,505,024 | 0 | 150,282,240 /150,282,240 /150,282,240 |
| 1 | 53,478,400 | 0 | 218,624,000 /218,624,000 /218,624,000 |
| 2 | 53,478,400 | 0 | 218,656,768 /218,656,768 /218,652,672 |

Thus native buffer ownership/lifetime reclamation worked, but **no corresponding
material Windows private-commit reduction** was observed, even after one second
without graph execution, allocations or input readback. Do not equate released
Vulkan allocation bytes with Windows commitment savings; deferred/driver behavior
and the actual private charge remain separate attribution questions.

Earlier contiguous matrices measured staging rather than substantial conversion
scratch. An attempted transposed-src0 fixture was rejected by ggml's contract
before graph execution; its failure/binary/source are retained. The corrected
padded views respect that contract. Zero-byte placeholders were removed from
allocation/release counts; earlier receipts remain unchanged. An initial harness
mistake called a nonexistent ownership `resume`; its suspended child was positively
retired before running. No failed fixture is relabeled a native pass.

### Real model, shared guarded controller

One explicit private diagnostic selector used the original model arguments and
native managed ownership/queue. It loaded in37.438s and returned two correct JSON
arithmetic answers, both natural stops:216/184 completion tokens and224 prompt
tokens each. Native MTP draft/acceptance counts were210/145 and156/131. The entire
diagnostic lasted300.438s including load/replies/unload, not five minutes of varied
project work. Report SHA256:
`c580a4462e7d2041067153ee40ea5ebd69c6a2cccb0ad78ee6f5beefb5fb77d0`.

There were2,342 structured native events /396 checkpoints across four contexts:

| Context | Largest retained workspace at its checkpoints |
| --- | ---: |
| 1 | 0 bytes |
| 2 | 4,449,280 bytes |
| 3 | 3,195,456 bytes |
| 4 | 16,384 bytes |

The conservative sum of these observed context peaks is **7,661,120 bytes**,
double-counting shared device staging and potentially non-overlapping contexts.
It is not an exact simultaneous global allocation census or a bound on unobserved
future workloads. In contrast, observed process peak private commitment was
**19,466,321,920 bytes**. The observed workspace sum is below0.04% of that peak.
This rules out these retained buffers as the dominant commitment in this run,
not for every possible context/vision workload.

Minimum host availability was8,334,123,008 bytes RAM /2,232,606,720 bytes commit
headroom. No adaptive trim was triggered; no private-commit saving from real-model
adaptation is claimed. There was no native/guard failure and backend/action/
telemetry retirement was positive. All other workloads stayed running.

The diagnostic's native rates were only1.47/1.79 generated tokens/s; there is no
matched control or demonstrated cause, and this is **not** a speed upgrade or a
qualified ordinary runtime. CPU-only timing measured `K32GetPerformanceInfo`
around3.76ms/call (two per checkpoint), not enough evidence to attribute the whole
slowdown. Keep the candidate unpromoted. Real-work stability remains open.

## Verification and restoration

- Native Release-build policy assertions are explicitly enabled and pass.
- 259 current Python CPU checks pass /one deliberate ownership skip (260 scheduled).
- Repository:125 Python syntax files /20 skills /22 PowerShell files pass.
- Three native source-hook checks and six recipe/bundle tests are included.
  The separate28 historical frozen-declaration refusals remain retained unchanged.
- The LunarG portable input was Authenticode-valid and SHA256-frozen before7-Zip
  extraction. No installer, SDK registration, driver/layer installation or global
  environment change occurred. Tools/headers stay process-scoped under D:.
- The private catalog addition and temporary26-file diagnostic controller were
  removed from active routing after positive retirement. Original catalog and
  descriptor bytes were restored. The selected canonical model is unloaded; the
  active25-file controller is still `recovery-accounting-2026-11-10`.
- The replaced goal remains separate and paused. No resume/clear/prompt/project
  write, commit, push, publication or CI was performed.

Receipts: `D:\Codex\strata\model-setup\2026-11-10-native-workspace-v1`.
Side-by-side unpromoted native stage:
`D:\Codex\strata\model-console\native-workspace-v1`.
Use the versioned `build-padded-probe-v5-receipt.json` for the current fixture;
earlier build manifests intentionally retain their original hashes.

## Next allocation question

Measure persistent model/KV/compute allocations and Windows private-region/driver
backing separately. Do not keep trimming this small workspace or lower guards to
claim success. Any next treatment must preserve model settings and unrelated goals,
retain the original evidence, and demonstrate actual commitment benefit plus
sustained correct inference before ordinary activation.

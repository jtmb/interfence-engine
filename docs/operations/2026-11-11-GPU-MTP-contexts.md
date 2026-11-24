# Actual GPU target/draft MTP contexts - 2026-11-11

## Result

Actual native target/draft contexts now execute `common_speculative_process`,
`common_speculative_draft` and `common_speculative_accept` on the pinned Vulkan
backend, using the unchanged **synthetic** token/hidden/logit graph. Independent
CPU contexts provide the numeric control. No learned or registered model is loaded.

| Gate | Observed result |
| --- | --- |
| Target/draft embedding, nextn and logit comparisons | 13,056 pass |
| Maximum absolute GPU/CPU error | 0.000137838768 at unchanged0.002 |
| Actual-input Q8 write bytes | 7,344 exact, native CPU and independent Python oracles |
| Actual draft proposals | Six, token-identical to CPU control |
| Candidate ID/logit/probability comparisons | 180 pass |
| Actual accepted verification-row components | 256 pass |
| Device-backed KV/recurrent storage owners | Six |
| Unsupported device-checkpoint refusals | Three, checked state bytes preserved |

**This qualifies successful GPU MTP processing and refusal preservation, not GPU
recovery, cancellation or ejection prevention.** Production, guards and retry
routes are unchanged. Material live-model savings and sustained correct inference
without ejections remain unproven.

Qualified mode is nonshared, single-head, two-sequence MTP with a256-cell synthetic
context, physical microbatch4 and probabilistic CPU sampling. Production context
131072, placement, precision, sampling and threads are unchanged. This is not
near128K quality, backend-sampler, grammar or shared/chained-head qualification.

## Device and execution evidence

A fixture-only initializer supplies native model placement metadata for the
explicitly selected device. It refuses preexisting placement or loaded tensor
owners and bounds fixture layer count. GPU copies of the existing deterministic
tables retain the same values and graph. The normal context constructor, native
hybrid target memory, draft KV memory and scheduler then run; no fake GPU buffer
or direct-operator substitute replaces those contexts.

The observed physical device matches guarded RX7900XT telemetry. Its Vulkan DLL
is the unchanged SHA256
`d98227226468d8e728b59734bd020f5c4a8c94bb6f7ff67985d10bb8a1556dcf`.
The module paths/hashes are checked; no inference `llama.dll` is loaded because
the existing CPU/static fixture build supplies the native classes.

Native evaluation callbacks observe the actual scheduler backend and buffer device
after synchronization. Target/draft show **54 /36 selected GPU operator events**,
including6 /9 flash-attention and6 /9 matrix events, plus24 target recurrent GPU
copies. No CPU event occurred among those observed classes. This does **not**
claim every graph operation was instrumented or that the fixture measures normal
async timing: observer callbacks introduce synchronization and split computation.

The exact Q8 gate reads the actual F32 prequant rows and actual destination bytes
after native writes. An independent Python F32/half/rounding oracle rechecks all
7,344 captured write bytes, including scale bytes. These are written-row checks,
not a claim that every unused cache byte or every future input was qualified.

## Refusal boundary, not rollback

Both individual GPU context capture attempts and group capture explicitly refuse
with `device context checkpoint unsupported`. Before/after comparisons preserve
**104,476 checked bytes**: canonical target/draft memory, full allocated cache and
recurrent tensor roots, and complete target/draft host output buffers. Hidden
pending/verification vectors and checkpoint identities also remain unchanged.
The same owners subsequently continue through processing, drafting, normal native
speculative-tail removal, target proposal verification, MTP catch-up and acceptance.

The byte count includes overlapping representations and is **not exact allocator
or host commitment accounting, a checkpoint payload, or memory savings**. No
device checkpoint was created or restored. CPU checkpoint support was not extended
by treating host-visible Vulkan memory as ordinary CPU ownership.

Dense Vulkan cancellation remains a separate unresolved contract. The existing
sparse-only callback path is unchanged, and this fixture registers no injected
abort callback or invented abort2. The external owned-Job watchdog remains an
emergency retirement mechanism, not state-preserving cancellation. Actual
in-flight dense abort, device restore/failure atomicity, concurrent server cancel
and request result publication still require qualification before retries.

## Evidence and failures

Private root: `D:\Codex\strata\model-setup\2026-11-11-gpu-mtp-v1`.
Current **`build-receipt-v2.json`** and **`native-result.json`** record the successful
owned run. All contexts/model owners retire before explicit Vulkan unload; the
DLL is observed absent, native exit0 and the owned Job empty. No fixture listener
or guard abort occurred.

The initial compile error is retained: the common target could not resolve a
root-relative JSON include. The correction uses its existing exported
`<nlohmann/json.hpp>` include; no dependency, graph, assertion or numeric gate was
changed. The original header, failed receipt/log and declaration pins remain.
A source-audit reader's Windows cp1252 decoding error is also recorded; explicit
UTF8 reading now proves exact native source transforms, without changing native
source encoding or waiving source pins.

**42 focused CPU checks** pass, not a new full-suite result. Repository checks
pass205 Python /20 skills /22 PowerShell. Eight deliberate saved-evidence
corruptions refuse; the successful GPU run was not repeated for reassurance.

`final-verification.json` confirms214 protected hashes and25 active deployed
modules unchanged, prior receipts/source pins reconciled to exact retained backups,
and all runtime DLLs unchanged. Final authenticated state is idle/unloaded with no
private listener; the replaced paused goal and original model-failure hash remain
intact. After positive retirement,144,996 bytes of only this fixture's child-scoped
regenerable AMD cache and four empty tmp directories were removed. Global/user
caches, reusable builds and durable evidence were not removed. No production
activation, goal mutation, service restart, commit, push, publication or CI occurred.

## Next gate

Implement and qualify an explicit device-state and cancellation/failure contract
with admitted capture costs and exclusive request ownership. Connect it to actual
server request/cancel/result publication only after positive rollback/refusal
evidence. Shared/chained heads, backend/grammar samplers, real allocation failures
and HTTP-thread admission remain open. Do not enable recovery or retry the
unchanged failed full-model allocation based on this bounded synthetic pass.
No user-only decision, credential or manual action blocks this engineering work.

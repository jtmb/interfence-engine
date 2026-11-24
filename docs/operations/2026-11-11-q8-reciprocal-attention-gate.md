# Q8 reciprocal traced; attention gate still failed - 2026-11-11

> Follow-up: [actual attention I/O and existing split-result readback](2026-11-11-attention-io-isolation.md)
> now verify the query/mask and localize the remaining discrepancy before final
> split reduction and inverse-V rotation. Both new diagnostics remain failed;
> no numeric, sparse or model acceptance is implied.

## Outcome

The actual GPU quantizer trace identifies a **one-F32-ULP reciprocal discrepancy**
at the original packed-Q8 failure. An isolated F32 FMA residual correction then
produces **191,488 exact initial packed K/V bytes** in a new diagnostic. However,
the untraced candidate and its diagnostic both **fail the unchanged 0.002
attention-output gate**. This is not a qualified rotation lifecycle or a fix for
model ejections. No sparse rotation run or production/model activation occurred.

The real HTTP pressure/abort boundary, whole hybrid/recurrent/MTP context,
material live-model savings and sustained correct inference remain unqualified.
Settings, weights, workloads, emergency guards and the replaced paused goal stay
unchanged. No user decision, credential or manual step is needed for the next
diagnostic.

## Actual shader observation

The trace runs the real F32-to-Q8/I64 `SET_ROWS` quantizer with its original
`int8_t(round(x0))` store intact. A separately compiled, explicitly fixture-gated
shader writes arithmetic into a separate 4,096-byte BDA buffer. It preserves the
three descriptors and existing push-constant ABI; otherwise-unused parameter
fields carry diagnostic address/selector only for this variant. It observes the
first eligible dispatch, source block608/destination block19, all32 components.
Unused trailing trace words are zero; each observed quantum reconciles with the
actual saved packed row.

| Component120 arithmetic | GPU trace | Independent CPU |
| --- | ---: | ---: |
| Input | 1.482421875 | 1.482421875 |
| Block absolute maximum | 2.96484375 | 2.96484375 |
| F32 scale | 0.023345226421952248 | 0.023345226421952248 |
| F32 reciprocal | 42.83531188964844 | 42.83530807495117 |
| Normalized input | 63.500003814697266 | 63.499996185302734 |
| Rounded/stored quantum | 64 | 63 |

Reciprocal bits are1110136668 vs1110136667: +1ULP. The trace reproduces the same
packed failure and attention maxima as the earlier controls. This observes the
diagnostic's first arithmetic divergence, **not every uninstrumented instruction
or a universal driver defect**. Instrumentation can affect code generation.
The earlier exact-halfway explanation stays refuted and its failure is preserved.

### Compiled and runtime SPIR-V are different stages

The ordinary **compiled** shader remains byte-identical to its preserved baseline,
SHA256 `ba5f825850867c8a228a167e796b92bf7e9ee695d5ac96b3a9b768cd9294d528`.
The first analyzer incorrectly compared that file directly with runtime-module
SPIR-V and refused it. Native pipeline creation already inserts supported FP16
RTE/DenormPreserve controls. Reconstructing that existing insertion yields exactly
the captured runtime file, including all bytes; five instructions/76 bytes are
added, with no other change. Its SHA256 is
`51d4354a9756f3a9ff866cd43bca70eac07f581dcfde3742af0dc48ffe45860e`.
The failed analyzer and exception remain immutable. This is an exact stage
reconciliation, not permission to ignore arbitrary SPIR-V differences.

## Separately declared correction and unchanged gate

The incremental candidate changes only the Q8 branch of `copy_to_quant.comp`:

```glsl
const float id_approx = (d != 0.0) ? 1.0/d : 0.0;
const bool refine = d > 0.0 && !isinf(d) && !isinf(id_approx);
precise float residual = refine ? fma(-d, id_approx, 1.0) : 0.0;
precise float id = refine ? fma(id_approx, residual, id_approx) : id_approx;
```

Scale computation, F16 scale storage, Q8 type and original rounding/store stay
unchanged. This uses F32 FMA, not F64, lower cache precision or a new attention
precision policy. A CPU exact-rational F32-FMA oracle checks the observed error,
adjacent reciprocal values for the fixture's rotated cache scales, midpoint/
subnormal/cancellation cases and zero/nonfinite fallback. These bounded source
tests are not a general proof of all-device reciprocal correctness.

The qualification manifest removes both quantizer-trace selection and retained-
output capture. The runner clears inherited trace/capture variables. The first
candidate therefore runs with no trace buffer, diagnostic shader selection or
prequant-output retention. It fails at the first full-builder write:

```text
ROTATION_NUMERIC_FAILED path=full-builder index=10369
actual=0.160505325 expected=0.162536576 error=0.00203125179 tolerance=0.002
```

The complete dense-first gate stops there; no sparse execution, read-only phase,
distant65024-row growth, save/clear/restore or memory comparison is admitted.
Do not raise tolerance, change inputs/masks, change cache/context/MTP/placement,
or use the packed correction alone to promote this candidate.

## New diagnostic: exact cache, remaining attention divergence

A separate retained-output diagnostic preserves the failed untraced source/DLL
and adds bounded captures of prequant values, all initial packed cache rows and
full attention outputs/reference. Quantizer tracing stays disabled; the shader is
byte-identical to the failed untraced candidate. Retention can affect allocation/
fusion, so this is not a replacement qualification.

Its saved-byte audit establishes:

- All22 prequant K/V tensors /180,224 F32 values match the independent Hadamard.
- All22 initial K/V tensors /191,488 packed bytes match both captured native CPU
  bytes and an independent rotate/Q8 quantizer, including the original bad byte.
- All11 attention outputs contain65,536 scalars each. Each has exactly one
  out-of-tolerance scalar, at index10369 (query2/head8/component129).
- Actual0.16050532460212708 vs CPU0.16253657639026642, absolute error
  0.0020312517881393433. Independent saved-data attention recomputation reproduces
  the CPU value exactly. This is still **11 failures among720,896 checked scalars**,
  not a passing-subset result.

Thus the diagnostic's remaining failure occurs after verified packed cache
contents, in attention/output processing. Actual internal query quantization,
scores, reductions and inverse-V output have not been captured. No exact cause
of this new attention error is claimed. It must be isolated without changing the
original inputs, native F32 attention policy or0.002 acceptance check.

## Evidence and remaining work

Trace root: `D:\Codex\strata\model-setup\2026-11-11-q8-quant-trace-v1`:

- `build-receipt.json`, `quant-trace-dense-v1/result.json`: traced failed run.
- `quant-trace-analysis.json`: all32 actual arithmetic records and packed-byte
  reconciliation. `trace-analyzer-stage-mismatch.json` and failed helper preserve
  the original SPIR-V stage-comparison mistake.
- `before-*`: original source/DLL/compiled SPIR-V inputs remain in place.

Candidate root: `D:\Codex\strata\model-setup\2026-11-11-q8-reciprocal-v1`:

- `declaration.json`, `build-receipt.json`: untraced qualification candidate;
  `rotation-reciprocal-dense-v1/result.json` remains **failed**.
- Current isolated runtime manifest: **`build-receipt-readback-v2.json`**,
  diagnostic-only. `rotation-reciprocal-dense-readback-v2/result.json` also remains
  **failed**. No sparse result exists.
- `reciprocal-readback-analysis.json`: exact cache bytes and remaining11 attention
  failures; raw78 captures stay private.
- `before-*`, `failed-untraced-v1-*`: traced predecessor and failed candidate
  source/DLL evidence. No staging builder was rerun over existing backups.

Next isolate the failing query/head's actual attention intermediates and inverse-
V output. Independently, native request-owner pressure refusal must not enter
the existing destructive compute-error path. Require state-preserving HTTP
backpressure/abort ownership and full hybrid/recurrent/MTP integration before a
guarded live-model savings or sustained-inference test. The original RAM/commit
failure witnesses remain unchanged; this quantizer investigation does not explain
them away or meet the overall ejection-prevention objective.

## Final verification

**348 CPU tests pass, one deliberate ownership skip (349 scheduled)**. Repository
checks pass170 Python syntax files /20 skills /22 PowerShell files. Compiled
candidate SPIR-V contains two FMA instructions and only16/32-bit float types,
not F64. Current source equals the declared Q8-only reciprocal transform;
native graph math and request-boundary source remain pinned.

All214 protected hashes and25 deployed modules match. Original model-failure
report, prior runtimes, traced predecessor, failed untraced candidate and all raw
failure evidence are preserved. All three new failed Jobs (trace, untraced and
readback) positively retired; their exact PIDs are absent. Ten completed setup
censuses are not a new memory-attribution result for failed computations. No
sparse run exists. Final controller is idle/unloaded with no private backend
listener; replaced goal ID/objective/status/budget are unchanged.

CPU scratch is verified absent; four empty owned scratch directories across the
two new receipt roots were removed. Reusable native source/build/SDK and unique
failure captures remain for the next attention diagnostic. Both roots have an
append-only `final-verification.json`; the candidate root explicitly records all
unqualified rotation/request/full-model/live-savings/sustained-inference gates.
No commit, push, publication, CI, model load or production activation occurred.

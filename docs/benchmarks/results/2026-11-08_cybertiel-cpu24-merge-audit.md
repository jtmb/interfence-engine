# CPU24 merge audit and continuous-domain candidate predeclaration

Date:2026-11-08,00:12 America/Toronto. **CPU-only; no new inference or GPU initialization.**

## Finding

The saved CPU24 answer joins consecutive integer endpoint values using
`previous_end + 1`. Its recorded reasoning explicitly treats the inputs as sets
of integer lattice points. The frozen reference instead treats merge intervals
as continuous spans, joining overlap or a shared endpoint without filling any
positive gap. This explains the retained merge failure; it does not prove a
placement-induced numerical or general capability regression.

The original public task says endpoint pairs are integers and overlapping or
touching intervals merge. The v1 clarification adds CLOSED intervals and retention
of single-point intervals, but does not explicitly distinguish continuous spans
with integer endpoints from a discrete integer-set domain. That leaves a plausible
domain interpretation ambiguity. The frozen oracle establishes the intended
continuous-domain result; keep it unchanged rather than accepting a different
union representation or dropping its failed cases.

## Verified retained failure

- Exact saved request equals the original v1 private predeclaration as a whole
  object, not just a hash fragment. Prompt SHA256:
  `7fb47d8f96c71d029f9d8dd57f8d71d1c1f97d7abc79dcd1f12c55665b1997c5`.
- All186 registry records remain. Normalized saved answer equals the code passed
  to the oracle; no answer edits or AST repairs were applied.
- Existing isolated bounded native CPU verifier reproduced the **same exit and
  stderr exactly**, including the merge failure at the retained position.
- Reply ended naturally at2474 tokens, below the8192 cap, and retrieved3/3 keys.
  Temperature0.6/top-k20/top-p0.95/min-p0, seed42 and unchanged penalties/thinking
  were retained. Effort remains omitted: this host workload uses the template's
  medium default, not native Low-worker acceptance. No truncation/sampler mismatch
  explains this failure.
- Frozen oracle SHA256 remains
  `9fc3c5e04e2ae56328eda4fb2c2b392ec88ba8ef18098d55506602ef904eab27`.
  All previous failures, raw answers and guards remain intact.

## One distinct candidate, declaration only

Source: `scripts/benchmarks/cybertiel_domain_candidate.py`.
ID: **`interval-continuous-domain-v2`**. It requires the exact audited v1 prompt
hash, appends only the following365-byte public contract text, and verifies its
output hash. V1's module, frozen prompt recipes, fixture, registry and oracle
were not rewritten. Already-treated/modified inputs fail closed.

> Domain clarification for merge_intervals: intervals are continuous spans of the real number line with integer-valued endpoints, not sets of lattice points. Touching means sharing an endpoint. Preserve every positive gap between intervals; consecutive integer endpoint values do not make separated intervals touch. Keep all previous requirements for both functions.

There are no private randomized cases, fixture seeds, expected outputs, failing
input examples or implementation algorithm in the suffix. This specifies the
intended public API domain, not a solution or weakened correctness check.

```text
control bytes:24425
new bytes:24790
suffix SHA256:f03e18840c523c7e35774c0eb0dfd279e9ab18d12e594f76e4f2aee625cd4ddd
candidate SHA256:f3286d42023b536b820c3434e3e893f835b610d6ffdf16f30fd8717364333350
registry records:186, unchanged
runtime:CPUgate/up24 +no-op-offload, ubatch128; all other pinned settings unchanged
sampler/template/output cap changes:none
resource/correctness guard changes:none
candidate executions:zero
host integration:not yet enabled
```

The complete proposed request is predeclared privately. Independent comparison
confirmed that restoring only its message content yields the exact old request;
no other field changed. The former failed identical request was not replayed.

For later integration, require exact new prompt/request bytes, retain all registry
records and measure added input tokens rather than resizing them away. Keep the
existing180s total code/vision callback,90s startup and strict guards. Use the same
frozen600-case/large-endpoint oracle and three-key retrieval first; only a pass
permits the already-predeclared visual phase. Failure stops and retains all
outcomes, without retries or answer repair. Native gameplay remains gated.

This is a **new prompt workload**, not a runtime optimization. A future pass
would not retroactively repair historical failures or establish general retained
capability. V1/v2 timings cannot form matched runtime controls; any later runtime
comparison must use identical versioned request bytes. No memory/TPS/vision/Doom
improvement is claimed from this audit.

## Private evidence and checks

Root:
`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_001258_130086_cpu24-merge-audit-domain-v2-predeclaration\`.
It retains `audit.json`, `v1-control-request-derived.json`,
`v2-candidate-request-predeclared.json` and `runtime-plan-fixed.json`.
Total63001bytes, below the256KiB CPU-audit estimate. No old witness was overwritten.

Audit SHA256:
`607a82bae2f55a8951fec13f544312ae6fbb9d374b53f85fb182480a59e00fc4`.
It records input/source/profile/catalog hashes and exact reproduced verifier
failure. The focused declaration check passed: exact append/output hash, unchanged
v1 request, rejection of modified control and double application. No live model,
controller, device action, prompt-token measurement or inferred pass was used.

See the [retained CPU24 screen](2026-11-08_cybertiel-cpu24-code-vision-screen.md).
Installed profile/catalog and current default remain unchanged. No runtime or
gameplay worker was started; broader qualification remains open.

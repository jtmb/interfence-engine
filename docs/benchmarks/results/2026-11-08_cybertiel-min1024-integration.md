# Image-min1024 integration: CPU checks pass, live admission refused

Date: 2026-11-08, 00:44–00:45 America/Toronto.

**At this report's timestamp: integrated and CPU-tested; actual image allocation
remained unverified.** One screen attempt was refused before model spawn by the
then-active18GiB initial RAM requirement. No coding/vision request or candidate
model load occurred in that attempt.

> **Historical scope:** this report records the 00:45 attempt under the then-active
> candidate-only18GiB RAM/29GiB commit admission extension. That attempt genuinely
> refused before spawn and remains unchanged. The extra gate was later removed;
> normal benchmark guards were retained. A separate subsequent base-guard run
> passed the coding/retrieval and original visual checks and verified1,075 actual
> image tokens. See the distinct [base-guard screen report](2026-11-08_cybertiel-min1024-baseguard-screen.md).

## Exact candidate integration

New explicit selector: `--cpu24-v2-vision-min1024 --vision-case <declaration>`.
Default remains no-load planning. It pins the original
[candidate declaration](2026-11-08_cybertiel-visual-grounding-audit.md) and proposed
runtime-plan hashes, then verifies the exact control before deriving the plan.
Only `--image-min-tokens 1024` is added. Existing selectors do not change.

Code request,186 registry records, visual question, PNG and private reference
retain their exact identities. The runner checks their declaration hashes along
with the complete guard-options dictionary. Model/placement/projector/context,
target/draft caches, MTP, threads, sampler, thinking/template and output cap remain.
The visual context recipe still uses the freshly passed coding answer, not the
historical failed visual reply or private expected values.

The candidate retains18GiB RAM/29GiB commit initial AND fresh pre-resume admission,
underlying8GiB admission/5GiB live stop, hard floors, GPU reserve, shared growth,
paging/errors/telemetry/ownership,90s startup and180s total callback. Code must
pass frozen oracle/retrieval/natural-stop/native metadata before vision.

## Actual image-token qualification

For this selector, the callback records a native-log offset immediately before
the visual request. Evidence parsing uses only that request's log tail, excluding
startup warmup and coding. It requires:

- Complete ordered positive image batches for a single image/chunk.
- Exactly one encode record and sampler record on the same native slot/task.
- Text tokens plus summed image tokens equal native total prompt tokens and the
  visual measurement's prompt count.
- Actual image-token sum **at least1024**, not merely the requested CLI flag.

Evidence is retained even if the visual assertion fails. Missing/ambiguous or
below-floor allocation prevents combined qualification. An ordinary visual pass
alone cannot qualify this candidate. No assertion or expected answer was weakened.

86 relevant native CPU tests passed with zero failures/errors/skips. Checks cover
the one-option plan difference, exact unchanged input/guard policy, and allocation
refusal for warmup-only, incomplete, duplicated, wrong-task, inconsistent totals
and220-token evidence. Existing ownership tests use a harmless Python child only;
no model is loaded by these tests. Native allocation evidence has not yet been
exercised by a real image request for this candidate.

## One attempted screen: refused before spawn

```text
initial available physical RAM:17.409988GiB
required:18GiB
physical shortfall:0.590012GiB
commit headroom:43.804230GiB (29GiB requirement satisfied)
stop:candidate initial physical RAM below 18GiB
spawn_attempted:false
model loads:0
coding/vision:NOT ATTEMPTED
actual image tokens:UNVERIFIED
```

There was no pre-resume check because no model child was created, and no child
retirement was required. The telemetry worker retired; final native read-only
checks found no model process or listener on8082/19082/19083. Preflight executable
enumeration is not a model load. The expected request remained saved but was not
sent: the summary's false `request_matches_predeclaration` reflects the absent
outgoing request, not a discovered transport mismatch.

No polling, retry, workload interruption, cache purge, guard relaxation, TV/voice
action or installed-runtime/default change occurred. Installed profile/catalog,
frozen oracle, runtime plan and run-source hashes were verified. Syntax checks
passed77 Python files and21 PowerShell files; the full repository check retains
17 pre-existing links into old `../strata`.

## Retained evidence and blocker

Under `D:\Codex\strata\benchmarks\2026-11-08\`:

- `2026-11-08_004429_534452_vision-min1024-integration-cpu-check`: tests/source
  hashes, no-load plan and repository-check result.
- `2026-11-08_004519_184320_cybertiel-cpu24-v2-vision-min1024-code-vision-host-screen`:
  manifest, expected request, preflight/guard refusal, summary and final verification.

Summary SHA256:
`dae4102c54d3a7164c3fcc91c5a91910550f3b558325aee1b7f428d3f073da54`.
Attempt evidence58011bytes before final verification, below128MiB stage bound.
No historical receipt/reference or original declaration was overwritten.

At the time of this refusal, the remaining blocker for that specific treatment was
fresh host capacity>=18GiB physical and>=29GiB commit at both admission points.
Do not retry that historical treatment against unchanged insufficient capacity or
stop unrelated work to manufacture it. The later base-guard screen is documented
separately above; neither screen establishes a matched speedup, sustained
qualification or Doom completion.

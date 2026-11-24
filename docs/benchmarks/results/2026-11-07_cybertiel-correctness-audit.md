# CyberTiel failed-answer audit and predeclared contract candidate

Date: 2026-11-07,22:51 America/Toronto. **No new inference or GPU initialization.**

This is the audit/predeclaration snapshot. The exact candidate was subsequently
integrated and run once at22:59; it passed the unchanged oracle and retrieval
under strict guards. See the [single-arm outcome](2026-11-07_cybertiel-contract-separation-host-screen.md).
The audit receipt and previous failed answers remain unchanged.

Decision: retain both failed answers and all previous rejected outcomes. The
frozen oracle failures reproduce offline. Predeclare exactly one new candidate,
`interval-contract-separation-v1`: append a public contract clarification to the
exact audited prompt, without changing sampler, template controls, runtime,
guards, oracle, fixtures or old prompt bytes. It is **not executed**, not a
demonstrated model-quality fix, and not a runtime speedup.

## Exact prompt and request audit

The two completed failed runs, ubatch64 and CPUgate/up22/ubatch128/no-op-offload,
used the same prompt content. Reconstructing186 synthetic registry records plus
the original `SHORT_PROMPT`, existing list-of-pairs contract and context-key
instruction reproduced both stored prompt SHA256 values exactly:

```text
control bytes: 23983
control SHA256: d3efa13ce665ea1b5919ecff1ab6633aa0926e06a3ae5a564fdcd33517e99ea8
actual chat prompt tokens in both completed runs: 8400
```

The exact reconstructed content and proposed request are retained privately. The
hash-matched `qwen36_performance_screen.py` request builder and verifier wrapper
also match each run's source fingerprint. Other orchestration/helper files gained
new candidates after the ubatch64 run; their entire-file hashes are not claimed
unchanged. The prompt-content hash independently verifies the reconstructed bytes.

These are derived request objects, not raw captured HTTP bodies. Final native
rendered prompt bytes were not saved, so that boundary is not claimed exact.

Both requests used:

```text
temperature0.6; top_k20; top_p0.95; min_p0
repeat_penalty1; presence_penalty0; frequency_penalty0
seed42 (derived from hash-matched request source)
chat_template_kwargs: {enable_thinking: true}
max_tokens8192; cache_prompt:false; no JSON response-format constraint
```

They ended naturally at3831 and4080 completion tokens, respectively, not at the
8192 cap. Ordered context-key retrieval passed for both. Markdown fences were
removed by the existing validator; normalized saved code exactly matched the
code passed to the oracle. Neither failure was a truncation, JSON-format mandate,
missing thinking flag, unsupported import or context-key retrieval failure.
This does not establish token-for-token determinism or broad model competence.

## Template finding: host screens are not the native Low worker

A bounded16MiB **read** of the unchanged GGUF prefix matched its pinned header
hash and every tokenizer-field hash. The30517-character embedded template has:

```jinja
{%- set enable_thinking = enable_thinking if enable_thinking is defined else true %}
{%- set _default_reasoning_effort = 'medium' %}
{%- set _effort_raw = (reasoning_effort | string | lower) if reasoning_effort is defined and reasoning_effort is not none else _default_reasoning_effort %}
```

The host requests omitted `reasoning_effort`; absent an explicit override, this
template selects medium. The pinned server code forwards explicit effort/kwargs;
the inspected profile provides no alternate effort override. Native Low-worker
acceptance remains separate. Do not describe these host screens as Low, or
silently lower/raise effort to obtain a performance or correctness pass.

GGUF template field SHA256:
`cf71428e5f24d8ac19a44fb2fe4502bdfd0d51060cc98effdfe3d9e512352920`.
Template text SHA256:
`b629ec1ffdcf88bd8b547f3eb7d5dbde61002fe2a2727c5720b2f48f5b6545e7`.
The inspection helper now has an optional `retain_chat_template` argument, false
by default. With the extra template key removed, all retained metadata matched
the prior header, preserving default inspection behavior. No weights were loaded.

## Prompt/oracle/answer findings

### Ubatch64: set-difference normalization

The public prompt requests sorted, disjoint, nonempty subtraction pieces and
refers to the base union. Its answer subtracts cuts from each sorted base interval
independently, then concatenates results without eliminating overlaps/duplicates.
That does not ensure the requested union-normalized output. The unchanged
normalization assertion fails immediately in the frozen suite. This is a semantic
implementation defect, not merely a verifier allowlist or formatting problem.

### No-op-offload: endpoint-contract ambiguity and conflation

The answer shares one helper across both functions, with `if e <= s: continue`.
This correctly removes empty half-open intervals but also removes single-point
intervals from `merge_intervals`. The frozen merge reference preserves them.

The original prompt permits `start <= end`, but never explicitly names the first
function's intervals as closed; it explicitly labels only subtraction half-open.
Therefore the endpoint distinction is underspecified in the text even though
the frozen oracle's intended closed-interval contract is clear. Earlier reports'
oracle failures remain valid; they do **not** by themselves prove a sampler,
quantization or runtime-induced capability regression. Clarify the intended
contract rather than dropping the oracle's single-point cases.

Both saved answers were revalidated and run through the existing isolated,
bounded CPU-only verifier. The same `normalization` and `merge` failures returned.
No answer was edited or repaired. The frozen oracle SHA256 remains:
`9fc3c5e04e2ae56328eda4fb2c2b392ec88ba8ef18098d55506602ef904eab27`.
The pre-existing wrapper's `any` builtin allowance and all assertions were left
unchanged. These failures are unrelated to that allowance.

## Candidate predeclared at22:51 (historical snapshot)

Declaration source: `scripts/benchmarks/cybertiel_contract_candidate.py`.
It accepts only the exact audited control-prompt hash and returns that prompt
unchanged plus this442-byte suffix:

> Contract clarification: keep the two endpoint conventions separate. merge_intervals uses CLOSED intervals with start <= end, so a single-point interval is valid and must not be discarded. subtract_intervals uses HALF-OPEN interval unions: overlapping or duplicate base/cut intervals must not produce overlapping or duplicate result pieces, and empty half-open pieces are omitted. Preserve every original requirement. Return only Python code.

This adds no oracle seed, randomized bounds, private failing input, expected
answer, solution algorithm or test fixture value. Its semantics explain the
intended public API requirements; the oracle and all original constraints remain.
The unchanged186-record registry and retrieval requirement stay in the prompt.
An altered control prompt, even with one extra newline, is rejected by the helper.

```text
candidate ID: interval-contract-separation-v1
suffix SHA256: 090b8f4e0b966bab5a96f62cd769abcc91600f3d7468b48889e02ad3bc3f7c28
candidate bytes: 24425
candidate SHA256: 7fb47d8f96c71d029f9d8dd57f8d71d1c1f97d7abc79dcd1f12c55665b1997c5
runtime: CPUgate/up22, ubatch128, no-op-offload; all other pinned settings fixed
sampler/template/output-cap changes: none
resource/correctness guard changes: none
candidate executions: zero
```

For a later authorized screen, submit only the new candidate request once, not
the failed identical request again. Keep all strict guards and existing time
bounds; do not retry until successful, disable thinking, lower temperature, change
weights/caches, patch answers or expose the oracle to the model. A failure is
retained. A pass would only support this clarified workload's instruction
adherence, not repair historical failures or qualify the original task unchanged.

**Comparison limits:** this is a prompt/workload treatment. It adds overhead and
has not been token-counted by the model. Measure its actual input size later;
do not remove registry records to hide that cost. It cannot be paired with old
different-prompt runs to claim TPS gains. Any subsequent runtime comparison needs
the same explicitly versioned clarified prompt on both arms and all original
quality/lifecycle gates. Generalization, sustained resources, native Low-worker
behavior and real Doom acceptance remain open.

## Private evidence and verification

Audit root:
`D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_225136_887548_cybertiel-correctness-audit-contract-separation-v1\`.
Files: `audit.json`, `control-request-derived.json`,
`candidate-request-predeclared.json`, `chat-template.jinja`. Total91217bytes,
below the256KiB CPU-audit output estimate. No existing witness was overwritten.
Audit SHA256:
`cc8fc52cdae0c13f51a0cc7aa2fb6f370681a5b4a5420fbf415905f85151a1a8`.

An initial audit stopped on an overbroad whole-runner source-hash assumption:
new candidate additions had legitimately changed orchestration/helper files.
Its177-byte `audit-incomplete.json` remains at the sibling root beginning
`2026-11-07_225011_777305_`. The completed audit explicitly separates that source
drift from hash-matched request/oracle sources and exact prompt content. No model
configuration was replayed and no model-quality assertion was weakened.

Verified exact old prompt hashes, answer normalization, the two reproduced oracle
failures, equal sampler snapshots, pinned template/prefix identity, unchanged
other metadata, candidate append-only scope and rejection of altered control.
No performance or improved correctness is claimed before actual inference.
See [no-op-offload outcome](2026-11-07_cybertiel-no-op-offload-host-screen.md).

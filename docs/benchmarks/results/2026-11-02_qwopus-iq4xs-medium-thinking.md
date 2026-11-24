# Qwopus IQ4_XS with medium thinking — 2026-11-02

Three fresh short coding replies pass the independent600-case interval oracle
and large-endpoint check at35.52/33.97/35.58 generatedt/s. Pooled engine throughput
is34.80t/s, including reasoning. This meets the30–35t/s screening target at short
input, not an occupied128K or broad quality acceptance claim. The following32K
screen failed its second reply, so that Q5_0 profile is not qualified for promotion.
The registered Q4 fallback/default is unchanged.

## Artifact and launch

The full local artifact is the pinned
`mradermacher/Qwopus3.8-27B-Coder-Flash-i1-GGUF` IQ4_XS,15,309,041,600bytes,
SHA256`823952864057845a6edffc201f5d4ebe902098763f0efc1756f4c35f45a3f023`.
It contains the actual block64 NextN head. No external head or duplicate weights
are used. Original tokenizer/template,131072 context capacity and one slot remain.

Windows llama.cpp b11988/Vulkan requests65 GPU layers, with gate/up tensors in
groups0–11 explicitly placed on CPU;6 decode/12 batch threads; batch512/ubatch128; CPU layout
repacking; GPU target and MTP K/V Q5_0; probabilistic MTP with maximum3 draft
tokens; confidence threshold0. Prompt cache and context checkpoints are disabled.
This reduces host memory but requires rereading repeated prompts.

Thinking is explicitly enabled with `reasoning_effort=medium`, both the baseline
and maximum selected effort. Temperature0.6, top_k20, top_p0.95, min_p0 and neutral
penalties match the earlier promising pilot. No high/xhigh or non-thinking run
counts toward these results. Q5 caches and IQ4_XS are explicitly selected precision
tradeoffs; these few coding checks do not prove general quality parity with Q4/Q8.

## Fresh short screen

Run: `2026-11-02_035739_qwopus-iq4xs-c131072-g65-ffn12-mtp3-t6-ub128-d0-code-explicit-qwopus-medium-repack-kvq5_0-CPUgateUp-tb12-temp0.6`.

| Position | Input / output tokens | Generatedt/s including reasoning | TTFT s | Task s | MTP accepted / offered | Correct |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 |182 /2185 |35.52 |0.593 |62.078 |1533 /1953 |Yes |
| 2 |182 /2829 |33.97 |0.531 |83.781 |1969 /2577 |Yes |
| 3 |182 /1160 |35.58 |0.531 |33.109 |818 /1029 |Yes |

All finish naturally. Native timing uses `(predicted_n - 1) / decode_seconds`;
the pooled numerator is6171 tokens and decode time177.310745s, yielding34.80t/s.
Prefill rates are316.28/340.93/345.37t/s with zero reused tokens. The code fixture
uses the previously frozen explicit base-list contract; it is not the146-token
historical Strata fixture and is not a cross-model quality ranking.

Model readiness took10.891s. Minimum available RAM was14.33GiB, minimum commit
headroom23.14GiB, peak dedicated GPU use18.22GiB and peak shared218.20MiB.
The full private Job retired, with no guard error. The run's empty scratch tree
was removed after positive retirement; removed file bytes0.

The earlier013241 one-reply pilot remains a separate witness at34.02t/s; it is not
substituted for any repeat here. Failed temperature1, truncated greedy-draft and
non-thinking diagnostics remain recorded in the IQ4 summary and private root.

## 32K input: failed repeated correctness

Run040136 uses the same model/settings with32,655 actual input tokens and zero
prompt reuse. Reply1 passes coding and all3 retrieval keys at33.22 generatedt/s,
TTFT95.266s and complete-task time139.063s. Reply2 finishes naturally with3800
output tokens at32.07t/s, TTFT95.813s and task time214.266s, and retrieves all keys,
but fails the unchanged interval oracle on randomized case12: it leaves an interval
that the cuts cover. Longer reasoning does not establish correct implementation.

The runner stops before repeat3 on that assertion and positively retires the Job.
The whole-run aggregate is unavailable; neither reply is selected as acceptance.
Minimum available RAM15.41GiB and peak dedicated GPU18.52GiB indicate no recorded
resource stop. The generated algorithm's error is observed; cache quantization or
model-state corruption as its cause is **not** established by these results.

## Q5_1: three correct32K replies

Run040956 changes only target/head K/V fromQ5_0 toQ5_1. Q5_1 adds a per-block
offset; improved general quality is not assumed from its larger representation.
The model, placement,131072 context and medium thinking stay the same.

| Position | Input / output tokens | Generatedt/s including reasoning | TTFT s | Task s | MTP accepted / offered | Code + ordered retrieval |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 |32655 /1311 |33.23 |94.609 |134.031 |936 /1122 |Pass |
| 2 |32655 /1827 |33.31 |94.110 |148.922 |1302 /1572 |Pass |
| 3 |32655 /4206 |32.18 |94.266 |224.922 |2964 /3723 |Pass |

Pooled engine generation is32.64t/s, including reasoning. Prefill measures
345.27/347.09/346.54t/s with no prompt reuse. Readiness took5.343s; minimum
available RAM15.66GiB and peak dedicated GPU18.71GiB. All three replies finish
naturally; the Job positively retires and its empty scratch is removed (0bytes).

This passes the32K screening target. It is not proof that the earlier failure was
caused byQ5_0, nor a completed interleaved quality/speed acceptance comparison.
The IQ4/Q5_1 runtime profile is prepared at
`D:\Codex\strata\profiles\qwopus-coder-flash-iq4xs-guarded.json`; it is not yet
registered in native OpenCode. Existing aliases/defaults remain unchanged.

## Near128K pilot and placement correction

Run041943 completes one127,991-token coding/retrieval reply:1539 output tokens,
25.77 generatedt/s including reasoning, TTFT610.594s and task time670.281s.
Prefill is209.67t/s, MTP accepts1102/1317 drafts, and code plus retrieval pass.
The output ceiling is3027 tokens. The raw recipe reserves64 tokens; with the
measured chat-template overhead, actual input plus that ceiling leaves54 tokens
within131072 capacity. The completed reply uses129,530 total tokens.
This does not meet30–35t/s at occupied128K.

During the second prefill, source/log inspection identified a placement mismatch:
the log reports65/66 offloaded, not all model layers. The
[b11988 placement code](https://github.com/ggml-org/llama.cpp/blob/b11988/src/llama-model.cpp)
uses `i_gpu_start = max(n_layer_all + 1 - n_gpu_layers, 0)`. With65 blocks including
NextN, requesting65 leaves layer0 on CPU in addition to explicit FFN overrides.
The earlier description that this placed every repeating layer on GPU was incorrect.
This is a source-supported placement inference to verify with a66-layer candidate;
it is not yet a measured speed improvement.

The operator ended only the exact private model process after confirming PID,
creation time, executable, complete argv, parent runner and private listener.
The guard positively retired the Job. The first pilot is retained; the interrupted
three-repeat batch has no acceptance aggregate. Its raw stop/connection-close
receipt and separate operator reason are preserved, not relabeled as a runtime
failure or completed three-repeat test.

Run043831 changes only GPU-layer request65 to66 with the same explicit CPU gate/up
overrides. Native logs confirm66/66 offload, CPU model buffer1727.89MiB versus
1839.74MiB, Vulkan model12861.46MiB versus12749.61MiB, and12.47MiB of recurrent
state moved from CPU to Vulkan. The requested layer placement change is verified.

Its first32K reply generates2814 tokens at32.28t/s, TTFT91.156s and task time
178.313s. Ordered retrieval passes, but interval subtraction fails on randomized
case1. The runner stops before repeat2 and positively retires. There is no speed
or quality promotion from this placement correction. The prepared65-layer profile
is retained; it is not replaced by the failed66-layer candidate.

The later Q3_K_L comparison is discontinued under the user's new IQ4_XS floor.
Its near128K prefill was deliberately ended with exact ownership and positive
retirement, without a completed reply. Qwopus tuning now continues only with
IQ4_XS or higher. Native OpenCode read/relay and matched promotion gates remain
open; no default has changed.

The original conservative physical/commit, paging, shared/dedicated GPU, event,
startup-timeout and exact-ownership guards remain unchanged. Source, profiles,
raw output and lifecycle evidence stay in their existing C:/D:/F: roles. The
runner now uses per-run D: cache/TEMP state, checks active Kali work before
starting and reconciles scratch only after a terminal ownership witness.

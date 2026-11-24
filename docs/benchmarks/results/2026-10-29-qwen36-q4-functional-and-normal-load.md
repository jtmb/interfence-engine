# 2026-10-29 Qwen3.6 Q4 functional check and normal-load screen

Decision: available in OpenCode as `strata/qwen36-q4`; no performance upgrade
accepted. The existing `strata/coder` default and qualified profile are preserved.

The pinned Unsloth UD-Q4_K_XL/MTP GGUF passed its full SHA256 check. Native Windows
Strata0.1.52 loaded it with131072 context, one slot, MTP2 and native CPU workers.
The RX7900XT held65/256 experts per layer; the engine reported a4.76GiB GPU expert
tier and18.75GiB pageable host expert pool. Total GPU use was approximately19.6GiB
and system RAM30.7/31.9GiB after the functional OpenCode request. These are actual
allocations, not a claim that only the experts outside VRAM consume host memory.

| Check | Observed result | Limit |
| --- | --- | --- |
| Cold load | Approximately248s, including199s native synthetic warm-up | Paging/startup cost under current system load |
| Direct API reply | Expected sentinel,9 output tokens, natural stop,2.84s wall time | Short functional request only |
| Native Kali OpenCode | `strata/qwen36-q4#fast`, expected sentinel, natural stop |5551-token prompt took206.4s to prefill |
| Standard Coder | Loaded successfully with the current qualified settings minus Huihui controls | No new throughput acceptance |
| Normal-load screening | Coder and Qwen attempts failed the sustained RAM floor | No complete correct-code aggregate |
| Live native footer | Full and compact engine TPS labels observed at120/60 columns | A live display reading is not a correct-code benchmark |
| Concurrent clients | Cancellation released Qwen; queued Standard then Uncensored loads completed | One engine sampled; runtime retirement checks also enforce exclusion |
| Five-minute idle | Qwen automatically retired after300s despite status polling | Final separate lifecycle run also explicitly unloaded |

The user explicitly authorized testing under normal load without the23GiB
benchmark preflight. The sustained1GiB benchmark floor remained enabled. Preserve
both failed runs; partial output rates are excluded from acceptance. The temporary
interactive load guard was removed, restoring native loading independently of
benchmark admission. Qwen's subsequent functional cold load succeeded.

Private receipts are under `D:\Codex\strata\delivery-20261029`, including
`native-qwen36-provider.json`, `qwen36-functional-reply.json` and
`normal-load-qwen-guard-reconcile.json`. Raw named screen runs remain under
`D:\Codex\strata\benchmarks\2026-10-29`. Source and credentials are excluded.
These minimal receipts retain the functional proof and failed-run explanation;
matched coding correctness,32K/near128K inputs and interleaved acceptance remain
open. No reference or nine-token decode rate substitutes for those gates.

The subsequent explicit runtime check is `native-runtime-qualification.json`;
its live frames are `live-generating-120.txt` and `live-generating-60.txt`. The
earlier `first-failure-native-runtime-qualification.json` contains the successful
actual five-minute idle observation. Preserve it and the theme-crash witness;
the false footer match and generating-state theme failure were fixed before the
successful final captures. These are functional receipts, not hidden benchmark
passes. During this qualification RAM availability briefly reached approximately
1MiB; sustained low-memory periods prevent the declared benchmark floor from
being waived implicitly. No settings, context limits or benchmark assertions were
reduced to produce a passing throughput result.

`qwen36-mtp-greedy-functional.json` confirms the optional variant's effective
sampling: an80-number sequence completed naturally and correctly,231 output
tokens,151/160 drafts accepted. Native decode was56.2tok/s over4.11s; this short
functional measurement is not a coding benchmark or a comparison with the
different150-number prompt above. The ordinary variant's inherited presence
penalty disables drafts even with temperature0. The optional variant explicitly
selects greedy decoding with penalties off, changing sampling behavior; its
coding-quality and long-context tradeoffs remain unqualified.

The real OpenCode `mtp-greedy` file-tool check also passed: its native `read` tool
completed and returned a random value absent from the prompt, which the model
then repeated. This checks real tool formation/execution in addition to the
scripted-provider recovery cases; it does not measure general coding quality.

The fresh `2026-10-29_130323_normal-load-matched-mtp-greedy-intervals-screen`
produced one natural Coder answer passing all600 oracle cases and ordered recall.
It was excluded because the Anthropic count route defaulted to thinking while
chat generation explicitly disabled it (4084 counted versus4044 actually read).
The next repeat hit the sustained RAM floor at618,684,416bytes available. The
count request now disables thinking too; the exact same prompt hash then counts
4044, matching actual engine/usage data. No count assertion was relaxed.

`2026-10-29_130843_normal-load-qwen36-mtp-aligned-intervals-screen` tested the
current native11-worker Qwen profile with the corrected accounting and explicit
greedy/no-penalty policy. It hit the RAM floor during loading and sent no coding
generation. Both runs confirmed final unload with no engine PIDs remaining.
The protected near128K prompt hash is unchanged, and both tokenizers count it as
127955 tokens with thinking disabled. Three-repeat screens and interleaved
acceptance remain unqualified; no further repetition under the same memory
condition is justified by these failures.

## Final guarded retries and qualification blocker

`2026-10-29_132214_normal-load-matched-aligned-headroom-intervals-screen`
retried after available RAM rose to18.02GiB. The control request again crossed
the retained1GiB floor (905.7MiB available); its stream was cancelled by the guard,
and the owned engine unloaded successfully.

The completed native file-tool test had left its own OpenCode location cached.
That exact idle qualification location was evicted through the native API;
histories and every other location were preserved. Observed available RAM then
rose to20.1GiB. No user workload, tuning, pagefile or model profile was changed.

`2026-10-29_132703_normal-load-matched-after-owned-cache-cleanup-intervals-screen`
then admitted at19.58GiB available and completed all three4085-token Coder control
requests. Each naturally completed, passed the600-case independent oracle and
ordered recall, and matched engine/usage token counts.

| Control repeat | Decode tok/s | First token |
| --- | ---: | ---: |
| 1 |43.4 |12.770s |
| 2 |48.2 |0.322s |
| 3 |53.4 |0.248s |

The control batch's weighted decode rate is48.034tok/s. The later repeats reuse
prompt/cache state; these are all three measured repeats, not selected maxima.
This is a partial short-context control measurement. The whole-run correct-code
aggregate remains unavailable because Qwen's cold load crossed the RAM floor at
529.3MiB available, before any coding generation was sent. At that sample the
Qwen process had23,385,354,240bytes RSS and20,442,509,312bytes private memory.

No Qwen coding TPS comparison,32K/near128K screen, interleaved acceptance or default
promotion is established. The same memory condition has persisted across three
goal turns, including fresh guarded retries after owned-cache cleanup. Functional
delivery remains usable; performance qualification is blocked until sufficient
headroom is available for the retained floor. All engines were positively retired
and the final service is unloaded. Minimal raw evidence and cleanup receipts stay
under the declared D: root.

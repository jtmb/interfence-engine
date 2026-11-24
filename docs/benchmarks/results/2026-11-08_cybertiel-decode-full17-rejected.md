# CyberTiel TPS phase: fewer handoffs did not raise decode TPS

Date: 2026-11-08, America/Toronto. Keep the qualified56TPS winner.

One fresh pair completed correctly and retired cleanly:

| Arm | Decode TPS | Prefill TPS | Output tokens | Wall s |
| --- | ---: | ---: | ---: | ---: |
| CPU26 gate/up control | 54.474 | 405.334 | 7535 | 159.390 |
| CPU17 gate/up/down candidate | 52.250 | 441.434 | 5599 | 126.515 |

**Decode fell4.08%; candidate rejected after the first pair.** Positions3–4 were
not attempted. Its shorter answer explains part of the lower wall time; that is
not a TPS improvement. Both replies passed the unchanged600-case interval oracle,
ordered retrieval, natural stop and exact request identity. Rates include reasoning,
not correct-code TPS. Prefill improved8.91% in this one pair but is deferred under
the owner's1.TPS/2.prefill order; this does not replace the faster decode winner.

Native evidence confirmed the intended mechanism: target graph splits54→36,
CPU model8067.31→8501.31MiB and Vulkan model13618.16→13184.16MiB. The434MiB host
increase matched frozen tensor-header arithmetic. Fewer transfers did not offset
the additional/different CPU expert work. No quantization, expert count, context,
Q8 target/draft cache, MTP3, sampler, request, batch512/ubatch256, thread16/12 or
resource/ownership guard changed. ReBAR and pageable CPU workspace were enabled
in both arms. Both backends and all workers retired; installed files were unchanged.

The next distinct TPS trial changes only MTP maximum draft length3→2 on the
qualified CPU26/ReBAR/pageable256 plan. Real MTP remains enabled. Candidate runs
first; only a complete correct>=58.8TPS result (5% above the qualified56TPS rate)
justifies a fresh control and the remaining B/A/A/B positions. A rejected one-arm
screen cannot produce a matched aggregate or acceptance claim. This avoids
repeated baseline loads for obviously weak candidates; prefill is still recorded.

Private evidence:
`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_064753_563002_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-decode-full17\`.

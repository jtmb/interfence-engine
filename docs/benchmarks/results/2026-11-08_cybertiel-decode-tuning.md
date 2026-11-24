# CyberTiel TPS-first tuning ledger

Owner's order: **1.TPS,2.prefill**. No quantization, expert-count, context-capacity,
Q8-cache, sampler, output-limit, guard or correctness relaxation. Installed
profiles/catalog are unchanged; these are private host screens.

**Newest aggressive target70TPS passed:** complete fresh CPU16/MTP2/CPU-vision
B/A/A/B reached74.03TPS (+23.44%) and775.20prefillTPS (+41.97%) against the latest
GPU-vision512 control. Four code and four real-image assertions passed; all guards
held. CPU encoder tradeoff and18.68MiB extra VRAM margin are explicit; no installed
promotion. [Full result and retained aggressive failures](2026-11-08_cybertiel-70tps-cpuvision-win.md).

**Latest phase2 winner:** a fresh complete restored-RAM ubatch512/256 comparison
passed all four correct replies:prefill456.64→542.57tok/s (+18.82%) and decode
57.62→59.85TPS (+3.85%). [Matched result and limits](2026-11-08_cybertiel-prefill512-restored-ram-win.md).
Earlier results below remain historical; no installed promotion occurred.

## Preserved winner

The complete [pageable256/ReBAR comparison](2026-11-08_cybertiel-pageable256-rebar-decode-win.md)
confirmed48.23→56.00TPS pooled (+16.11%), with four complete correct replies and
clean retirement. This remains the qualified TPS control. Rates include reasoning;
they are not final-code-only throughput. Prefill−2.51% was explicitly deferred.

## Subsequent candidates

| Candidate | Complete output / quality | Decode result | Decision |
| --- | --- | --- | --- |
| CPU27/MTP6 | No complete reply;180s inference timeout | Last partial native progress44.55TPS; not a complete-answer rate | Reject; keep MTP3 winner; no second pair |
| Full CPU17 experts/MTP3 | Correct5599-token reply |52.25vs fresh54.47control (−4.08%) | Reject after one pair; shorter reply/wall time not TPS gain |
| CPU26/t16/MTP2 | Correct3531-token reply, natural stop, ordered retrieval,600-case oracle |58.025TPS, unpaired;423.048prefillTPS;81.062s request wall | Promising but below predeclared58.8TPS screen threshold; no fresh control spent, no matched aggregate/promotion |
| CPU26/t24/MTP2 | Correct3531-token reply, natural stop, ordered retrieval,600-case oracle |57.653TPS, unpaired;398.385prefillTPS;82.703s wall | Below58.8TPS screen floor; no fresh control spent; no matched aggregate |
| CPU26/t16/MTP3, draft confidence0.5 | Correct5073-token reply, natural stop, ordered retrieval,600-case oracle |56.170TPS, unpaired;419.683prefillTPS;110.687s wall | Below58.8TPS decode floor; no fresh control spent; all retired, installed files unchanged |

MTP2's2758draft tokens/2151accepted confirm real speculation, not an MTP-off
shortcut. Its shorter reasoning/output is disclosed separately from per-token
speed; a natural complete shorter answer is not truncation. Minimum available RAM
8,214,007,808bytes, minimum commit headroom13,450,403,840bytes, peak dedicated GPU
20,133,326,848bytes and peak shared192,520,192bytes remained within default guards.
Backend and both workers retired, exact request and installed-file preservation
passed. One successful pilot does not establish a paired upgrade.

The24-worker candidate changed only decode workers16→24 relative to the promising
MTP2 pilot, preserving12 prefill workers. It did not cross the screen floor. The
subsequent native confidence0.5 treatment retained MTP max3 and all16/12 workers. Source
inspection confirmed that its MTP loop stops drafting when the top draft
candidate's probability falls below `p_min`; target sampling stays unchanged.
This targets wasted low-confidence drafts rather than deeper fixed drafting.
It completed correctly but did not cross its decode pilot floor. The4053draft
tokens/3199accepted confirm real speculation. This static cutoff is not the
DSpark calibrated survival/hardware-cost scheduling researched afterward.

The owner has now authorized the next concrete prefill experiment: retain the
qualified MTP3/ReBAR/pageable256 winner and change ONLY target ubatch256→384.
The saved no-load declaration verified artifacts and host preflight; it does not
establish actual model-allocation admission. Candidate-first B/A/A/B requires
>=420.465prefillTPS and>=56.000decodeTPS in a complete correct pilot before fresh
controls. A first pair must gain5% prefill without losing decode. Final matched
screening requires>=5% pooled/paired-geometric prefill, both pairs faster, and no
pooled/paired-geometric decode regression, with all original guards and retirement.
No new binary build, weights, installed profile or broad suite is involved.
The384 first pair subsequently passed correctness but gained only0.71% prefill;
512 and aligned batch768/ubatch384 hit the original RAM floor, the latter before
readiness under worse host pressure. No qualified faster-prefill result or
installed promotion. [Full prefill outcomes and blocker](2026-11-08_cybertiel-prefill-screens.md).

## Private evidence

Root: `D:\Codex\strata\benchmarks\2026-11-08\`.

- MTP2 pilot: `2026-11-08_065625_298171_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-decode-mtp2`.
- MTP2/t24 no-spawn declaration: `2026-11-08_070149_decode-mtp2_threads24-candidate-first-rebar-pageable256-predeclaration`.
- MTP2/t24 pilot: `2026-11-08_070203_247484_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-decode-mtp2_threads24`.
- Confidence0.5 no-spawn declaration: `2026-11-08_070720_decode-pmin50-candidate-first-rebar-pageable256-predeclaration`.
- Confidence0.5 completed pilot: `2026-11-08_070733_298769_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-decode-pmin50`.
- Prefill384 no-spawn declaration: `2026-11-08_073819_prefill384-candidate-first-predeclaration`.
- [MTP6 failure](2026-11-08_cybertiel-decode-mtp6-rejected.md).
- [Full17 first-pair rejection](2026-11-08_cybertiel-decode-full17-rejected.md).

Relevant candidate identity and BAAB pooling checks passed. The repository-wide
static check parsed Python/PowerShell successfully but reported17 pre-existing
links into the absent sibling `strata` checkout; no new report link was among
those failures. These unrelated links were not rewritten as part of performance
tuning. Tests never substitute for actual guarded model/quality evidence.

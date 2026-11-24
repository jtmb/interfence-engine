# CyberTiel TPS phase: deeper MTP rejected

Date: 2026-11-08, America/Toronto. The owner's order is1.TPS,2.prefill.

**Keep the qualified56TPS MTP3/ReBAR/pageable256 winner.** The distinct CPU27/MTP6
candidate exceeded the unchanged180s inference bound; it did not complete an
answer or earn a correctness/TPS verdict. No second pair was spent. This failure
does not invalidate the earlier complete+16.11% matched ReBAR decode gain.

| Position | Configuration | Result |
| ---: | --- | --- |
| 1 | CPU26 gate/up, MTP3, ReBAR/pageable256 | Complete correct7535-token reply;56.348TPS,438.306prefillTPS;153.219s wall |
| 2 | CPU27 gate/up, MTP6, ReBAR/pageable256 | Inference timeout; no complete answer |
| 3–4 | Second pair | Not attempted |

The candidate kept UD-Q4_K_XL, every expert, context131072, Q8 target/draft caches,
exact V2 request/sampler/output allowance, batch512/ubatch256,16/12 threads,
original CPU/Vulkan DLLs and default resource/ownership guards. One extra CPU
gate/up layer offset deeper recurrent GPU state; native `n_rs_seq=6` confirmed
activation. No resource/error/telemetry guard fired. Minimum available RAM was
8,613,761,024bytes, minimum commit headroom14,523,285,504bytes, peak dedicated GPU
20,053,995,520bytes and peak shared209,629,184bytes.

At the last diagnostic native progress sample,7,056generated tokens averaged
44.55TPS. That partial rate is **not** a complete-answer measurement or accepted
comparison; it does explain rejecting deeper drafting rather than extending the
timeout. Both backends and every started action/telemetry worker retired cleanly;
installed profile/catalog hashes remained unchanged. No unchanged replay.

Next distinct TPS mechanism: colocate all gate/up/down experts on17 CPU layers
instead of splitting gate/up across26 layers. Frozen header storage arithmetic
adds434MiB to CPU expert residency and removes the same amount from GPU model
weights, while reducing the number of split CPU/GPU expert-layer boundaries.
Retain MTP3, ReBAR, pageable256 and all other settings. Screen one clean pair,
continue ABBA only for>=5% decode gain, and leave prefill optimization deferred.

Private evidence:
`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_063849_358933_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen-pageable-u256-decode-mtp3-vs-mtp6-cpu27\`.

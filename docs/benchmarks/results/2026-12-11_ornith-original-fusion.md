# Fused activation preparation on original Q4_K blocks

`mxjkxzel-qs-sdx1kt`. Reject replacement of paired MMVQ. Fusion helps
the custom four-row kernel but loses to paired MMVQ in reverse order.
A position-balanced diagnostic also favors paired MMVQ overall.

## Matched projection screen

Use `paired_planes.generate(fixture, fused=True, original=True)` with
the pinned `163417_combined` fixture, same manifest, seeded banks,
CUDA 12.4 compute_61 PTX and GTX 1660 Ti as `7e77672`. No weight
conversion or split allocation. Only the 48 KiB slice scratch is added.
Use S (two serial passes), A (paired MMVQ), B (four-row unfused), C
(four-row fused). B and C both dispatch `project<cols,false>` with
original blocks. Only C combines quantization and slice preparation
for the 216 Q4_K projections. All paired paths use the same Q6_K kernels.

`175137_original-fusion`: 17 rounds SABC then 17 CBAS. Host launch
through synchronization, excluding poisoning and checks. First / median
of next 16, ms per pair. Only forward S is projection-first.

| Order | S | A | B | C |
| --- | ---: | ---: | ---: | ---: |
| Forward | 468.2291 / 41.8435 | 27.2292 / 22.06995 | 26.4212 / 22.2977 | 22.3128 / 21.4264 |
| Reverse | 41.5933 / 41.7625 | 21.9463 / 21.3950 | 21.9653 / 22.3495 | 21.3836 / 21.88645 |

C won 15/16 then 1/16 against A (2.92% faster then 2.30% slower by
median), 16/16 then 15/16 against B. The rule required lower medians
than both A and B in both orders. Even 21.4264 exceeds the 21.14 ms
prose pair budget from `b5ba3ec` before attention, replay and drafting.

## Order diagnostic

`175247_balanced-fusion`: add `balanced=True`. One warmup block then
eight measured blocks, each SACB, ABSC, BCAS, CSBA. Every arm occupies
each slot once per block, and each directed pair occurs once within
the four sequences, excluding boundaries. Slot medians (eight samples)
and pooled warm medians (32 samples), ms:

| Slot | S | A | B | C |
| --- | ---: | ---: | ---: | ---: |
| 1 | 42.05105 | 21.4345 | 22.4425 | 21.9087 |
| 2 | 42.05785 | 22.0551 | 22.55875 | 21.6707 |
| 3 | 42.0642 | 21.5728 | 22.65885 | 21.56375 |
| 4 | 42.3111 | 21.5338 | 22.18655 | 21.9104 |
| Pooled | 42.06635 | 21.5927 | 22.48395 | 21.74885 |

C won 12/32 within-sequence comparisons against A and 31/32 against B.
Its pooled median was 0.72% slower than A and 3.27% faster than B.
The diagnostic does not establish a cause for the order effect.

Across both processes all 280 calls passed finite and byte checks on
3,350,528 floats each. All 24 saved outputs matched the `7e77672`
serial hash; the two columns were distinct in all 256 chunks. Free
memory reported 4984 MiB before and after scratch allocation, minimum
sampled 4976 MiB versus 1024 floor. Both sources and both prior layouts
regenerated exactly as text. Unloaded controller boundaries, unchanged
watchdog digest. Synthetic projections only; no live throughput claim.

Private 2026-12-11 SHA-256:

- Original results `4bc6790f548f623aa0c3dad9dda260f0540f52c7377a45998521fa5671a0bb7c`
- Original CUDA `c3a2aeb2d2f49805fa95fe362ffb327e5e0c2c70e06679a4f3a304963f83558c`
- Balanced results `0e1e9cda5b8bc4f46177f11decd71657ad449ca6b156dced3de0ed6286f12448`
- Balanced CUDA `a57c9c4120a38ca069b186f5dc6b5d65f4fbbc90ab7b910cca9f09b0ccf3e62d`

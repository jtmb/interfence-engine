# Paired Q4_K weight planes and activation fusion

`mxjkpzgl-q8-p6e9am`. Reject both candidates against paired MMVQ.
Fusion beats the same split layout without fusion in all 32 warm
comparisons, but loses to paired MMVQ in reverse order. The predeclared
screen required lower medians than both controls in both orders.

## What changed

Use `paired_planes.generate` on the private `163417_combined` CUDA
fixture, with its pinned projection manifest and dense MMVQ include.
Compile as in `00acb09` (CUDA 12.4 compute_61 PTX on GTX 1660 Ti).
The first build `174602_planes` stopped at a duplicate loop increment
in the generated reduction. Corrected before running either experiment.

S runs two serial passes. A runs paired MMVQ. B and C specialize the
four-row projection from `32bf091` to two columns. Four warps retain
serial accumulation order, then two warps each reduce one column.
Only the 216 Q4_K projections change; all paired paths use the same
Q6_K kernels. The same seeded quantized banks repeat across operations.

- `174634_planes`: B uses original blocks. C separates each 144-byte
  block into 16 bytes of metadata and 16 adjacent eight-byte pairs.
  Within each eight-word group, lane j reads words j and j+4 as one
  `int2`. No change in numerical encoding or total weight bytes.
- `174752_fused-planes`: B is now the split path. C quantizes directly
  into the lane slices, using warp-local shared storage and the same
  half-rounded scale. This removes 216 preparation launches and the
  write and subsequent consumption of 2,285,568 logical intermediate
  bytes per pair. Physical memory traffic was not measured.

## Timing and checks

Per process: 17 rounds SABC, then 17 CBAS. Host dispatch through stream
sync, including quantization and slice preparation. Exclude poisoning,
readback and verification. First within order / median of next 16, ms
per two-column projection stack. Only the first S is projection-first.

| Run / order | S | A | B | C |
| --- | ---: | ---: | ---: | ---: |
| Layout forward | 182.3136 / 41.88865 | 27.3890 / 22.02815 | 26.5463 / 22.37330 | 23.6928 / 22.12035 |
| Layout reverse | 42.9732 / 41.88230 | 21.7210 / 21.53495 | 22.1509 / 22.15320 | 22.0779 / 22.43435 |
| Fusion forward | 218.4238 / 41.98510 | 27.1302 / 22.05300 | 24.9901 / 22.10150 | 24.1467 / 21.42745 |
| Fusion reverse | 41.8126 / 42.01940 | 21.2047 / 21.37675 | 21.9063 / 22.26380 | 21.2088 / 21.72735 |

Layout C beat A in 7/16 and 0/16 rounds, B in 13/16 and 1/16.
Fusion C beat A in 16/16 and 2/16, B in 16/16 both ways. Fusion
reduced B medians 3.05% and 2.41%, but changed A by −2.84% and +1.64%.
Even without attention, recurrence or drafting, the `b5ba3ec` prose
trajectory allows only 21.14 ms per pair (297053 IDs / 234193 steps
at 60 IDs/s). Neither C meets that budget.

First bank conversion including cold launch and synchronization cost
320.2036 / 261.1076 ms respectively, outside projection timing. The
synthetic fixture kept both banks: extra split storage 27 MiB plus
48 KiB slice scratch. Both runs showed 4984 MiB free before the extra
allocations, 4956 after, minimum sampled 4948 (1024 floor). These are
not full-model residency or conversion estimates.

272 finite, byte-matched passes of 3,350,528 floats each, including
serial references. All 16 saved arrays matched, with distinct columns
in every one of 256 chunks. Both sources regenerated from pinned inputs.
Unloaded controller boundaries and unchanged watchdog digest. No live
acceptance, service performance or qualification claim.

Private 2026-12-11 SHA-256:

- Layout results `cd36dcdcae472cd1d07a154cc852fa5b43ad2deb51c214062bf21bfcfdbc7485`
- Layout CUDA `fd3cc4241961b8a6d3b3ba06b83598be4239b5564076cbc735b15db63bdcf71b`
- Fusion results `71f25f03dc40b01feb52d81bc3c8c739b746e4fb0e8443bd4a91bcb8771e909c`
- Fusion CUDA `aeffd4dbc094fe8183f29f61157201a4e4b0c4ccbeab0da41175e6120ada1ac9`
- Output `d0cdb0dbffa1cf24b02b2107a0d0c546d2f46c9f3f9eefc6eca4dca259f65dce`

# Aligned paired Q6_K reads

`mxjl46fo-rc-fx19fd`, private run `2026-12-11_175731_q6-planes`.
Retain for combined synthetic testing. The aligned layout beat both
paired controls in both scopes, but projections alone still exceed the
21.14 ms per step allowed by the frozen `b5ba3ec` prose trajectory
(297053 IDs / 234193 steps at 60 IDs/s). No live throughput claim.

## Design

Generate with `paired_q6.generate` on the pinned `163417_combined`
fixture and its original dense MMVQ include and manifest, as in
`d217eb0`. GTX 1660 Ti, CUDA 12.4 compute_61 PTX. S is two serial
MMVQ passes, A paired MMVQ. B and C share two-row, four-warp paired
arithmetic using the original Q6_K vector dot helper. B reads original
blocks. C reads separate arrays of 128 low-bit bytes, 64 high-bit
bytes, 16 signed scales and one half per block. This keeps 210 bytes
and permits aligned eight-byte reads instead of stepping by 210 bytes.
Physical traffic was not measured. Q4_K stays on MMVQ.

One process, Q6_K then mixed, each with one warmup block then eight
measured blocks of SACB, ABSC, BCAS, CSBA. Host dispatch through stream
synchronization including activation quantization, excluding poisoning,
readback, verification and one-time conversion. First call in scope /
warm median of 32, ms per pair:

| Scope | S | A | B | C |
| --- | ---: | ---: | ---: | ---: |
| 33 Q6_K | 156.1341 / 14.88025 | 10.1703 / 7.69305 | 10.1209 / 7.70635 | 7.3437 / 7.16445 |
| All 249 | 41.9361 / 41.87990 | 22.0807 / 21.65760 | 21.6970 / 21.75240 | 21.6562 / 21.23300 |

Warm medians by sequence, A / B / C (eight samples each):

| Sequence | Q6_K | All |
| --- | --- | --- |
| SACB | 7.72435 / 7.75570 / 7.16215 | 22.38275 / 21.58110 / 21.17345 |
| ABSC | 7.67645 / 7.68000 / 7.17955 | 21.41590 / 21.70990 / 21.32225 |
| BCAS | 7.66065 / 7.73290 / 7.16925 | 21.48020 / 21.69100 / 21.07700 |
| CSBA | 7.74335 / 7.70780 / 7.17350 | 21.66360 / 21.89110 / 21.43640 |

C won 32/32 against each paired control on Q6_K (6.87% below A,
7.03% below B), 29/32 against each on mixed (1.96% and 2.39%).
Converting one repeated 105 MiB bank took 227.9601 ms first launch,
0.8986 ms warm median of five. The fixture held both versions; free
memory 4984 MiB before, 4880 after allocation, 4872 sampled minimum
against 1024 floor. This does not establish full-model fit or startup
cost. A real implementation would need bounded conversion and storage.

All 288 calls passed finite and serial byte checks. All 32 saved arrays
matched their scope reference; distinct columns in all 40 / 256 chunks.
The 832512 Q6_K floats also matched the extracted subset of the 3350528
mixed floats. Source regenerated exactly as text. Controller unloaded at
both boundaries, 131072 configuration and watchdog digest unchanged.
No model load, attention, rollback, sampling or service measurement.

SHA-256:

- Results `5b491650e582fc8a3b698f35401380ad83362c9bbe7bef15a88becf48bfc4781`
- CUDA `4015a6426dc60846928a6df6e2d3e5076528b06a4d4162cec13c686df1bf7f2b`
- Q6_K `5c36ba7d266e09a09c138571ac16d4f6e6ae0f64d848257b6170597426b36805`
- Mixed `d0cdb0dbffa1cf24b02b2107a0d0c546d2f46c9f3f9eefc6eca4dca259f65dce`

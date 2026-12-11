# Tiled Q6_K prefill: exact outputs, both candidates rejected

`mxjlw5fe-ti-sc5so7`. GTX 1660 Ti, CUDA 12.4 compute_61 PTX. Generate
from the pinned `180956_q6-inplace` source with `q6_prefill.generate`,
vendored CUDA headers and `row_metadata` false (182057) or true (182233).
The latter assigns four scale words and one factor to five row-warp lanes.
Earlier builds 181945 (ambiguous kernel names) and 182019 (captured
template arguments) failed before timing. Both logs are retained.

Each process used one 1,839,022,080-byte synthetic bank, 33 matrices in
40 chunks, dense unfused MMQ with Q8_1 inputs, all logits, J24 for 20
columns and J64 for 64. Each round: original M, convert, tiled T, T,
restore, M. Time quantization, dispatch and stream synchronization;
exclude conversion, buffer initialization and readback. Exclude round
zero at each width. Reject any increase in either direction's warm
median at either width, any byte mismatch or less than 1024 MiB free.

| Run | Width | Forward M / T ms | Reverse M / T ms | T wins forward / reverse (of 8 each) |
|---|---:|---:|---:|---:|
|182057|20|21.27475 / 20.98435|21.17435 / 21.02455|8 / 8|
|182057|64|34.06490 / 34.06810|33.92570 / 34.03810|5 / 1|
|182233|20|21.33380 / 21.47155|21.17285 / 21.54665|1 / 0|
|182233|64|34.03100 / 34.78035|33.93335 / 34.80270|1 / 0|

Direct tiled reads missed at 64 by 0.0094% and 0.3313%. These small
differences fail the screen without establishing a systematic slowdown.
Row-local metadata missed all four gates.

| Run | Width | Excluded M T T M (ms, ordered first use) |
|---|---:|---|
|182057|20|295.5514 27.5264 26.7390 24.5730|
|182057|64|34.2207 95.8745 63.4360 63.9186|
|182233|20|263.7354 28.3527 28.2552 27.6651|
|182233|64|33.7428 100.7720 69.8772 53.9970|

First conversion / inverse: 430.2865 / 22.2332 and 472.1949 / 22.1615 ms.
Both runs sampled 5024 MiB free before bank allocation, 3270 after,
3262 minimum and 5016 after bank release. Three complete bank checks
per process passed (converted, restored, final restored).

All 144 calls produced finite arrays. The first original per width per
process was the oracle for the remaining 35 calls. Saved originals and
tiled outputs also matched across runs, with distinct columns in every
chunk. Both generated sources reproduced. Controller unloaded at both
boundaries, 131072 context, watchdog digest unchanged. This stresses
all output rows; it does not measure selected-logit prompt latency,
model residency, sampling or committed token rate.

SHA-256 receipts:

- 20, 8,325,120 floats: `6ab6921bfb7b9198b7998bbbe0d956e2fe0fa2d668d1cc772f109d882761dec5`
- 64, 26,640,384 floats: `39494fa998d602b276432ca3bcf731ef6e916d62769f8a6bc0d78a6352b0fd52`
- 182057 results `02a7abe6094b9c55e4715184abbbc54e5d0d8d37023b4065b38417f143ce2523`
- 182057 CUDA `2ddc52d3acc205538df97857a978778b33b3827a6aa0e2688b749578226577d9`
- 182233 results `e31174971b4aa712cbcade8c6dc3dd073252c637d768d337523bafca593086ab`
- 182233 CUDA `92b4576128052ac1882158f3f6a85e4ea256f8a3782cb49f010ca99ac1fd385f`

## Follow-up: two J32 tiles at width 64

`mxjm84l7-ue-2nou0x`, `182730_q6-j32`. Use `split64=True` with the
same protocol, original J64 against direct tiled J32. All 36 calls
passed; saved outputs matched the archived 64-column hash above.
Reject: forward 34.94110 / 43.19235 ms (0/8 wins), reverse 34.87700 /
42.93175 ms (1/8), pooled 34.87700 / 43.16345 ms (+23.76%). This
compares the combined layout and tile choice against the original,
not tile width alone. Excluded first M T T M: 279.7636, 85.4232,
78.9839, 44.7157 ms. First conversion / inverse 308.0690 / 22.1792 ms.
All three full-bank checks passed. Free MiB before / allocated /
minimum / released: 5024 / 3270 / 3262 / 5016. Source regenerated,
controller unloaded, context 131072 and watchdog digest unchanged.

- Results `d6ded7749c2ad302f1a4c015460062a0a2252561bed33cccadfec54628d56898`
- CUDA `f52319ee13c4abf76a67b1f19743212f6a5eb208984495d14c1cb6ee314f3c15`

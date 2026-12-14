# Uninterrupted selective startup through the first projections

`mxjn00m1-xb-jbsuzz`, `184957_q6-first`. The cache-disabled O T T O
sequence failed its forward gate. This is a synthetic projection timing,
not a model load or live token rate.

## Design

Generate from `183628_q6-resident/same_width_fixture.cu` with
`q6_first.generate`. Conversion is compiled in a separate translation
unit as native sm_75; `cuobjdump` listed sm_75 cubins and sm_61 PTX in
the same executable. The projection paths remain compute_61 PTX,
covering 31 full matrices and the two tail matrices. One synthetic
1,839,022,080-byte bank; the last 875,642,880 bytes are convertible.

Each fresh process clears outputs and scratch, uploads the synthetic
bank pattern, then times from the first conversion
launch through a synchronized first selected 20-column projection and
first width-one decode projection. There is **no bank verification
between conversion and either projection**. O runs no conversion and
times the same projections from an original bank. T converts first,
then projects through the resident tiled readers. Restore, readback,
comparison and logging follow the timed interval.

Reported cumulative intervals: conversion (T only), through the prompt
projection, through decode. Four fresh cache-disabled processes in
O T T O order. Require both cumulative boundaries no higher for T than
O in each pairing.

## Results

All values ms. Conversion first.

| Position | Arm | Conversion | Prompt | Decode |
|---|---|---:|---:|---:|
|0|O|0.0001|397.1045|406.7238|
|1|T|10.7670|480.0309|488.4718|
|2|T|10.9027|392.5309|401.1378|
|3|O|0.0001|470.3193|479.9422|

First pair: T was 82.9264 ms slower to the prompt and 81.7480 ms slower
to decode. Second pair: T was 77.7884 and 78.8044 ms faster. Conversion
itself took only about 10.8 ms, so the remainder is in the first
projection calls, whose absolute times varied by 73-88 ms between
positions of the same arm. The forward gate failed.

## Populated-cache control

`185133_q6-cached` reuses the same executable with
`CUDA_CACHE_DISABLE=0` and one private cache directory per position,
681,650 bytes each. For each position a prime process runs first, then a
test process whose timings are compared. Both phases produced the same
archived outputs and matched every guard endpoint.

| Position | Arm | Prime prompt / decode | Test prompt / decode |
|---|---|---:|---:|
|0|O|414.1086 / 423.7531|25.9213 / 35.5436|
|1|T|404.8032 / 413.2333|35.5076 / 44.1468|
|2|T|491.0574 / 499.5493|36.5170 / 45.0353|
|3|O|423.4140 / 433.1313|25.9682 / 35.5918|

A populated cache removes most of the first-call cost for both arms.
It does not help T: in both test pairings T was behind at the prompt
boundary (9.5863 ms for T1/O0, 10.5488 ms for T2/O3) and at decode
(8.6032 and 9.4435 ms), against the same binary and identical inputs.
This is consistent with conversion taking about 10.7 ms while the
first tiled projections recover only a fraction of a millisecond.
The T penalty is therefore not JIT attributable, and no startup gain
is established. Retain this result; a conversion can only pay back
if it overlaps data loading or is amortized over many decode steps.

## Checks

Both O and T produced the archived selected-prompt hash
`cd7c6127...dd5db7` (3,529,216 floats) and decode hash `24c8844d...31c64`
(416,256 floats). Full-bank checks passed after each process; minimum
free GPU memory observed was 3262 MiB, and 3270 MiB was the post-bank
value (1024 floor). Controller unloaded with
131072 configuration and unchanged watchdog digest at every boundary.

- CUDA SHA-256 `9890c16d08976273515680b1825b1d6025046de05347bfe4e0258a01b82fcb44`
- Native-unit SHA-256 `7196823f07d5637555c3f2f7f045a9ddb15f56e0f997b445df1263416750fe77`
- 184957 results SHA-256 `3ef744a40f68a7c3de15963776404ab618d941bc72879b4108f01bc569b38719`
- 185133 results SHA-256 `99a6467b1be9f0d42b0f6553234327a8a54811db8cb6198ccd815b46ea7c321b`

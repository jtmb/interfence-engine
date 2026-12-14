# Selective Q6_K conversion in isolation

`mxjmo5jn-w5-bfahs5`, private run `184013_q6-cold`. Generate with
`q6_cold.generate` from `183628_q6-resident` and its `ops.inc`. Compile
the same standalone source with CUDA 12.4 C++17 `-O3`, either compute_61
PTX or native sm_75 only. `cuobjdump` listed sm_61 PTX and sm_75 cubins
respectively. GTX 1660 Ti, fresh processes in AB/BA order, driver cache
disabled. One first forward/inverse pair and eight warm pairs per
process. Time the two tail kernels through stream synchronization,
after CUDA initialization, allocation and synthetic upload. No MMQ or
MMVQ code in either executable.

| Position | Image | First forward / inverse ms | Warm median forward / inverse ms |
|---|---|---:|---:|
|0|PTX|31.4056 / 10.4655|10.66235 / 10.54535|
|1|Native|10.7933 / 10.4679|10.66550 / 10.56030|
|2|Native|10.7316 / 10.4668|10.64930 / 10.54410|
|3|PTX|24.8876 / 10.4556|10.65935 / 10.55100|

The first warm forward call spiked in **all four processes**. This
pair follows the initial full-bank restoration check. It remains in
each eight-pair median. Three of four inverse calls also spiked:

| Position | Image | First warm forward / inverse ms |
|---|---|---:|
|0|PTX|156.0588 / 83.0966|
|1|Native|156.7129 / 157.9534|
|2|Native|155.3093 / 10.5566|
|3|PTX|155.8495 / 84.9381|

The cause is unresolved. The native image did not remove the forward
spike, so the roughly 10.8 ms first use is not a latency bound.

Native first conversion saved 20.6123 and 14.1560 ms against adjacent
PTX controls. Warm forward time increased 0.00315 ms in the first pair
and decreased 0.01005 ms in the second. Retain native isolation for
startup investigation only. Neither standalone build reproduced the
634.5429 ms first use in the combined probe. Different translation
units and process conditions prevent attributing that difference to
JIT alone. Deferring work to the first projection could erase a saving.

Each process checked the entire 1,839,022,080-byte bank after converting
the 875,642,880-byte tail, after restoring it and after the warm rounds.
All twelve comparisons passed. Free GPU memory before / minimum / after
release was 5134 / 3380 / 5134 MiB in each process, above the 1024 MiB
floor. Generated source reproduced. Controller unloaded, context 131072,
watchdog digest unchanged before and after the complete comparison.
The retained results do not record separate snapshots for each process.
No model load.

- CUDA SHA-256 `813971db787f87fdbe0c600b1788510265f0f51972d92d4d0a00da9b9205b80c`
- Results SHA-256 `07e2912435e851064b93a0a80b9dfec556919617023f978f6bc2d8f7b2958810`

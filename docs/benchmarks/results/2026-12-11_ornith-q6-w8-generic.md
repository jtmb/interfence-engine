# Tiled Q6_K at width eight against the serial reference

`mxjpzr1o-yz-umijrk`, `201152_q6-w8-generic`. Under the serial-exact
four-warp configuration, the width-eight MMVQ batch from the resident
tiled bank matched eight width-one calls byte for byte and was 13.8%
faster in both orders. Synthetic single-matrix projection only.

## Design

`q6_w8_generic.generate` layers on the reviewed `q6_w8` fixture, itself
generated from the pinned `183628_q6-resident` source and
`154153_serial-four-warp/mmvq-dense.inc`. It makes two changes: the
table id passed to `calc_launch_params` becomes `MMVQ_PARAMETERS_GENERIC`
instead of `get_device_table_id(device.cc)`, and a serial-reference block
is inserted before the matched rounds. The host reports compute 7.5, so
its Turing table gives two warps at width eight, while the sm_61 PTX
kernel's own constexpr table is generic and gives four. The generic
choice makes the launch match the compiled kernel and is the
configuration reviewed as serial-exact in
`2026-12-11_ornith-serial-arithmetic.md`.

One matrix of 32,768 rows by K = 4096, 524,288 blocks, 110,100,480
bytes, quantized Q6_K weights from seeded random floats through the
installed library. Before the matched rounds, one width-eight batch is
compared byte for byte with eight width-one calls over the same
activation columns. Then M T T M rounds: original, convert, tiled,
tiled, restore, original, one unscored and eight scored.

| Measurement | M ms | T ms | Reduction | T wins of 8 |
|---|---:|---:|---:|---:|
|Forward|3.75845|3.23960|13.805%|8|
|Reverse|3.75845|3.23925|13.814%|8|

First round, ordered first use: M 3.7627, T 3.2396, T 3.2462, M 3.7581 ms.
The serial comparison printed `serial-exact 0 8`: zero mismatches over
262,144 floats. All 36 batch calls matched the first original output, so
the tiled bank reproduced the serial-exact batch exactly.

## Checks

Four full-bank comparisons passed, including the converted tile layout
against an independently transposed host copy. Free GPU memory was
5134 MiB before allocation, 5018 MiB minimum and 5126 MiB after release,
above the 1024 MiB floor. Controller unloaded, context 131072 and the
same watchdog digest at both boundaries. No model load or live timing.

Two earlier runs in this family are preserved and not used:

- `201012_q6-w8-generic`: illegal memory access, because the fixture
  passed a host vector as the kernel output. Fixed by allocating a
  device buffer.
- `201105_q6-w8-generic`: the executable ran cleanly with the same
  source hash and `serial-exact 0 8`, but the driver then failed an
  assertion that included the serial line's trailing `8` in its
  minimum-memory check, so it wrote no calls or medians. `201152`
  reran after that driver fix; its medians are 13.805% and 13.814%
  against the earlier 13.782% and 13.732%. Only `201152` is the
  accepted receipt.

SHA-256:

- Source `515870b29cf66fd71a506320ba28a95acac4ee132b85efef1bbcd672589675e5`
- Patched dense include `18c503871667256304c37b74f7170f883390f379420159e30993715f6fd62bde`
- Executable `0b0705985175f4f92d2739ba1db9a7cd221f176e83211b3b2812de6db4a41d22`
- Results `606828b27e66575eed01d220f88784c32ccb5de7200be71922b1ca79f5157263`

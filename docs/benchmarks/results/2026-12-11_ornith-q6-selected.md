# Early-selected prompt output: reject tiled Q6_K

`mxjmb2fy-uw-ri3pbv`, `183015_q6-selected`. Generate with
`q6_selected.generate` from the pinned `180956_q6-inplace` source and
vendored CUDA headers. Use the same GTX 1660 Ti compute_61 PTX setup
and one-bank M T T M protocol as `182057_q6-prefill`. In this synthetic
early-crop case the first 31 matrices take all columns (MMQ J24/64).
Only the final FFN down projection and output head take column width-1,
using original MMVQ versus the reviewed single-token tiled reader.
Each operation has its own synthetic input view, not hidden states from
the preceding operation. No conversion between readers in the same pass.

Exclude round zero; require no median increase in either direction at
either width. Times include quantization and synchronization, not bank
conversion, clearing or readback. M is original, T tiled.

| Width | Forward M / T ms | Reverse M / T ms | Warm wins forward / reverse |
|---|---:|---:|---:|
|20|15.24100 / 15.20515|15.23280 / 15.25210|7/8 and 4/8|
|64|22.33535 / 22.32485|22.18625 / 22.39990|4/8 and 1/8|

Reverse medians rose 0.13% and 0.96%, failing the gate. Excluded
first rounds in order (ms): 306.8220, 19.2165, 18.7780, 19.9453;
22.4561, 22.4798, 22.4151, 22.1488. First conversion / inverse
855.1624 / 241.6386 ms. Free GPU memory before / after allocation /
minimum / after bank release: 5024 / 3270 / 3262 / 5016 MiB (1024 floor).

All 72 calls passed finite and byte checks against each width's first
original. Both 163840-row MMQ prefixes matched the corresponding
archived all-logit control. Both selected projections differed between
widths. Three complete 1,839,022,080-byte layout checks passed. Source
regenerated. Controller unloaded with 131072 configuration and unchanged
watchdog digest at both boundaries. No live performance claim.

SHA-256:

- 20, 3,529,216 floats `cd7c61270fa97eaff1ecf3fa072c1a579c2f711a58afb5a7b15a13ea19dd5db7`
- 64, 10,738,176 floats `c03019e677b1e7bf48c0e1e929dd14f8dfec89a87ba9d96c6cb8a8ca36277183`
- CUDA `4fa25a38bd6ee36bb14095a02a58abb423f4058fe5ede3bc3ef1c274e73c6408`
- Results `67ff01bc4784496168602ac6796e7c249063fd719e7c8578acca413d88d2dc8e`

# Width-eight tiled Q6_K under the Turing launch table

`mxkh87xe` plan step 5, private run `2026-12-12_091853_q6-w8-turing`. A
native sm_75 build, where host and device both select the Turing table,
keeps byte equality with eight width-one calls and is still faster with
the tiled bank. This is synthetic single-matrix projection timing.

## Design

`q6_w8_generic.generate` output with the generic table override removed,
so `calc_launch_params` uses `get_device_table_id(device.cc)` and the
device kernel's own table is Turing, and with the fixture's compiled-arch
assert changed from 610 to 750. Built with
`--generate-code=arch=compute_75,code=sm_75`; `cuobjdump` listed sm_75
cubins. One matrix, 32,768 rows by K = 4096, 110,100,480 bytes,
properly quantized Q6_K weights from the installed library. Before the
matched rounds, one width-eight batch is compared byte for byte with
eight width-one calls. Then M T T M rounds, one unscored and eight
scored.

| Measurement | M ms | T ms | Reduction | T wins of 8 |
|---|---:|---:|---:|---:|
|Forward|3.40700|3.11435|8.590%|7|
|Reverse|3.38390|3.12125|7.762%|7|

The serial comparison printed `serial-exact 0 8`: zero mismatches over
262,144 floats. Under the forced generic table the same fixture measured
13.805% and 13.814%, so the real Turing launch parameters keep exactness
but give back about half the gain.

## Checks

Four full-bank comparisons passed, including the converted layout
against a host transpose. Free GPU memory was 5134 MiB before,
5018 MiB minimum and 5126 MiB after release, above the 1024 MiB floor.
Controller unloaded, context 131072, no admission marker before or after.
No model load or live timing.

This satisfies plan step 5. Steps 1-4 (per-tensor layout, tiled-aware MMQ,
upload hooks, startup self-check) are unstarted, and step 7 still needs
owner approval.

SHA-256:

- Source `8a19c974811862246e7d13d3bcdfb77440b8270f5d3b132d0646691b39f7f5ad`
- Executable `0f670da679ad7926960ed64bf06e7b17bef27b1eefefca51f68d524832525dcb`
- Dense include `18c503871667256304c37b74f7170f883390f379420159e30993715f6fd62bde`
- Results `16b4f343f8342ad49818b804d56c507c1436831d3dcb59af40afd8075ca92bf8`

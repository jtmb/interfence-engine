# Generic table clarification in the combined fixture

`mxjqgenj-zh-78a41k`, `202335_q6-stack-generic`. This run changed a
source argument that already resolved to the same value at runtime, so
it reconfirms the `195623` configuration rather than testing a new one.
Exactness held in both processes. The width-two timing comparison is
still dominated by process drift. No speed claim.

## What was and was not changed

`q6_stack_tiled_generic.generate` replaces
`get_device_table_id(device.cc)` with `MMVQ_PARAMETERS_GENERIC` in the
shared `run_graph` launch. The host overload of `get_device_table_id`
selects Turing only when `ggml_cuda_highest_compiled_arch(cc)` is at
least Volta. This build contains only compute_61 PTX, and the fixture
asserts that 610 is the highest compiled arch, so the parent run
already passed the generic table. The edit is therefore a runtime
no-op; my earlier premise that compute 7.5 selected the Turing table
was wrong, and the earlier claim that width one ran with four warps
"for the first time" is withdrawn.

Because the compiled kernel's constexpr table is also generic, launch
and kernel agreed already in `195623`. This run does not exercise width
eight: each process runs one width-one launch and 200 width-two
launches. It cannot characterize eight-wide timing.

Everything else matches `195623`: same pinned `180151_q6-stack`
fixture, Q6_K window bank, `Q6_TILED` switch, Q8 KV attention at 8192
positions, GDN, rollback and serial-oracle assertions. Inputs were
regenerated from the preserved recipe (285,605,888 bytes,
`ee4fb1ba...b703`); the copies in both run directories were removed
after this report was corrected.

## Warm medians, 24 rounds, first round excluded (ms)

| Order | Width | n | reuse | Planes | Tiled | Change | Tiled wins |
|---|---:|---:|---:|---:|---:|---:|---:|
|0|2|1|0|24.9759|26.8806|+7.626%|3|
|0|2|1|1|24.4915|25.4749|+4.016%|4|
|0|2|2|0|24.3955|26.3508|+8.015%|5|
|0|2|2|1|24.0175|25.1408|+4.677%|7|
|1|2|1|0|26.8974|25.3064|-5.915%|16|
|1|2|1|1|25.8618|25.0741|-3.045%|15|
|1|2|2|0|26.4350|24.9065|-5.782%|15|
|1|2|2|1|25.3561|24.1817|-4.632%|15|

Reuse-zero rows are identical code between processes and show drift of
+8.0% in order 0 and -5.9% in order 1. After subtracting that drift,
reuse rows span roughly -3.6% to +2.9% with contradictory signs, so no
tiled gain or loss is demonstrated. This matches `195623`.

## Checks

Both processes exited zero, so every projection, attention, GDN and
rollback assertion passed. Minimum free GPU memory was 2048 MiB with
planes and 1942 MiB with the tiled bank, above the 1024 MiB floor.
Controller unloaded, context 131072 and unchanged watchdog digest at
both boundaries. Planar setup 4.3205 / 3.8689 ms, tiled 5.2506 ms.

SHA-256:

- Source `80210bdc938056936275b29daa91808cabc172f34e9ac4c6abad89d328f18b17`
- Results `1ba6eef2d291e8b1eb7a99fe623abec49546dd8e0ff402a8c41956c70b7aa6d1`

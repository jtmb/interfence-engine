# Generic four-warp table in the combined fixture

`mxjqgenj-zh-78a41k`, `202335_q6-stack-generic`. Exactness held in both
processes, but the schedule only exercises widths one and two, so this
run cannot characterize width eight. The width-two comparison remains
dominated by process drift. No speed claim.

## Design

`q6_stack_tiled_generic.generate` layers on `q6_stack_tiled`, itself
generated from the pinned `180151_q6-stack` fixture. It changes one
argument: `get_device_table_id(device.cc)` becomes
`MMVQ_PARAMETERS_GENERIC` in the shared `run_graph` launch. The host
reports compute 7.5, selecting the Turing table, while the sm_61 PTX
kernel's own constexpr table is generic. At width one Turing chooses two
warps for Q6_K and generic chooses four; at width eight, two versus four.
Only one launch of each width per process occurs, so this does not test
eight-wide timing.

Everything else matches `195623`: same Q6_K window bank, same
`Q6_TILED` switch for the aligned width-two arm, same Q8 KV attention at
8192 positions, GDN, rollback and in-fixture byte assertions against the
serial oracle. Inputs were regenerated from the preserved recipe
(285,605,888 bytes, `ee4fb1ba...b703`) and deleted after the run.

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
+8.0% and -5.8% with opposite signs across orders. After subtracting
that drift, the reuse rows give contradictory signs (+/-3 to +3%), so no
tiled gain or loss is demonstrated. This matches `195623`.

## Checks

Both processes exited zero, so every projection, attention, GDN and
rollback assertion passed. The width-one row ran with four warps instead
of two for the first time in this fixture, and still matched. Minimum
free GPU memory was 2048 MiB with planes and 1942 MiB with the tiled
bank. Controller unloaded, context 131072 and unchanged watchdog digest
at both boundaries. Planar setup 4.3205 / 3.8689 ms, tiled 5.2506 ms.

SHA-256:

- Source `80210bdc938056936275b29daa91808cabc172f34e9ac4c6abad89d328f18b17`
- Results `1ba6eef2d291e8b1eb7a99fe623abec49546dd8e0ff402a8c41956c70b7aa6d1`

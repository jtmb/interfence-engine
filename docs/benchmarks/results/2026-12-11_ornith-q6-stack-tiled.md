# Tiled Q6_K inside the combined verifier fixture

`mxjp6td3-yj-j7h7sf`, `195623_q6-stack-tiled`. The resident tiled Q6_K
reader reproduced every serial-oracle byte asserted by the combined
projection, attention and GDN fixture. It did not beat the aligned-plane
arm on timing. Keep the aligned layout for promotion; tiled stays a
synthetic fallback candidate.

## Design

Add one layer over the reviewed `180151_q6-stack` fixture with
`q6_stack_tiled.generate`. That fixture is pinned at `481209e2...`.
The inserted code copies the first 32,768-row Q6_K window of `w6`
(524,288 blocks, 110,100,480 bytes) into one bank, transposes it with
the reviewed convert kernel and adds a `Q6_TILED` environment switch.
When set, the aligned projection at the reuse positions calls the
reviewed width-two tiled reader instead of the four-plane kernel.
Everything else is unchanged: Q4_K projections, the Q8 KV attention at
8192 active positions, GDN state updates, rollback and every harness
assertion.

`inputs.bin` was regenerated with the preserved driver recipe from
`combined.py`: numpy seed 1949 + 8192, the same tensors, and the
archived serial attention oracle
`2026-12-11_155932_attention/8192-AB-A.f32`
(`6354427d...6585`). It is 285,605,888 bytes, hash `ee4fb1ba...b703`,
and was deleted after the run. Both processes asserted all projection,
attention, GDN and rollback outputs against their serial references.

## Warm medians, 24 rounds each, first round excluded (ms)

| Order | Width | n | reuse | Control planes | Tiled | Change | Tiled wins |
|---|---:|---:|---:|---:|---:|---:|---:|
|0|2|1|0|25.2494|27.0058|+6.956%|4|
|0|2|1|1|24.6077|25.2297|+2.528%|1|
|0|2|2|0|24.3760|25.3179|+3.864%|1|
|0|2|2|1|24.0408|26.1524|+8.784%|1|
|1|2|1|0|28.1275|27.9141|-0.759%|14|
|1|2|1|1|26.7344|26.9215|+0.700%|16|
|1|2|2|0|27.4743|27.7122|+0.866%|14|
|1|2|2|1|25.8969|26.2217|+1.254%|13|

Reuse rows are the only ones whose code differs between runs. Reuse
zero rows are identical code and show process drift. After that
drift, the tiled arm is roughly neutral to slower than the aligned
planes. No tiled mean or median is lower in both orders. The setup
cost also favors planes: 3.4736 ms to split versus 5.0202 ms to copy
and convert.

## Checks

Minimum free GPU memory was 2048 MiB with planes and 1942 MiB with the
tiled bank, above the 1024 MiB floor. The controller stayed unloaded
with 131072 configuration and the same watchdog digest before and
after. Both runs passed every in-fixture byte assertion. Real Ornith
Q6_K bytes were used through the installed library, which is stronger
than the synthetic-tensor exactness tests.

This remains one fixture at 8192 active KV positions. It does not measure
131072-token recall, live tokens per second, sampling or quality.

SHA-256:

- Fixture source `91f0ac61a7c3243aeeab37b5eb9f1cc8a8e6d38c99983f3629417d157dd0321b`
- Executable `115289162cb09326cc25aa2ce3c9c7ac99a88e7e7dee51bb73c771222bc214a8`
- Results `c746ba2b099816a2cb7bb29b0723675c0ec4bc5fd0ef7bfd545b86603fcc1718`
- Inputs `ee4fb1ba46d60b3be51633eed601c1a9826a5b89a2b73eaecaa467a52956b703`

# The selective conversion spike follows a long gap

`mxjmu38h-wr-tjhatk`, `184538_q6-gap`. Moving the restored-bank check
one pair later moved the roughly 156 ms forward spike one pair later
in both immediate runs. A host-only pause also reproduced the spike
before that check. A device readback between those two conversions
is therefore not necessary. This test does not identify a GPU clock,
power state, scheduling mechanism or exact delay threshold.

## Matched design

Generate from `184013_q6-cold/cold.cu` with `q6_gap.generate` and the
same `ops.inc`. CUDA 12.4 C++17 `-O3`, compute_75 to sm_75, GTX 1660 Ti.
One executable, six fresh processes in R I H H I R order with driver
cache disabled. Each uploads the same synthetic bank, converts the
875,642,880-byte tail, checks the mixed bank and restores it. Then:

- R: check the restored bank before warm pair 1.
- I: run warm pair 1 immediately; check the restored bank before pair 2.
- H: like I, but first pause the host for the duration of position 0's
  restored-bank check (2839.9750 ms), without accessing the device.

All three check the restored bank again after warm pair 8. Moving the
check changes which restoration is inspected; I and H do not directly
inspect the initial restoration before pair 1. Gap times measure the
intervention only. Conversion times include launch through stream sync,
excluding verification, pauses, memory sampling and logging. Flag
individual conversions above 100 ms. No positions discarded.

## Results

All values in ms. Pairs list forward / inverse. Zero denotes no
deliberate intervention, not zero elapsed time between launches.

| Position | Initial pair | Gap 1 | Warm pair 1 | Gap 2 | Warm pair 2 |
|---|---:|---:|---:|---:|---:|
|0 R|10.6554 / 10.4269|2839.9750|155.8940 / 69.7611|0|10.6653 / 10.5480|
|1 I|10.6977 / 10.4212|0|10.4648 / 10.3611|2791.2476|156.5269 / 127.1444|
|2 H|10.6595 / 10.4242|2844.1009|156.4616 / 156.4513|2772.4538|155.9613 / 100.0993|
|3 H|10.8811 / 10.4658|2845.5897|157.6152 / 10.9836|2694.1643|56.5620 / 56.0031|
|4 I|10.6912 / 10.4562|0|10.4630 / 10.3707|2836.6908|156.2145 / 15.2843|
|5 R|10.6629 / 10.4324|2813.3198|156.1208 / 125.1229|0|10.6630 / 10.5540|

Seven of eight forwards immediately following the listed long gaps
exceeded 100 ms. None of the other 40 warm forwards did. Four warm
inverses exceeded 100 ms. Position 3 also had a slower interval below
the threshold: warm pairs 3 and 4 were 55.6473 / 55.7512 and 55.7058 /
23.9023 ms. Every other pair 3-8 measurement was at most 10.6808 ms.
The initial inverse followed mixed-bank verification in all six runs
and stayed below 10.47 ms. Do not generalize the spike to every check.

For a combined startup test, measure uninterrupted conversion through
first projection, then verify bytes outside the interval. Keep a separate
post-gap measurement; an uninterrupted median cannot bound resume latency.

## Checks

All 18 comparisons covered 1,839,022,080 bytes each. GPU free before /
minimum / released was 5134 / 3380 / 5134 MiB in all six processes
(1024 MiB floor). All twelve per-process controller snapshots matched:
unloaded, context 131072, unchanged watchdog digest. Regenerated source,
binary and six log hashes verified. No live model or throughput test.

- CUDA SHA-256 `22e7e509773a99a6ebb57cfacd7559b5a8c59bf497880c7681e04b01661604d6`
- Results SHA-256 `040c1f1035e84836c28f6f7282033ccccabe7d75e91ba560cf303e91ada6d2c1`

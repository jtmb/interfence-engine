# Combined verifier at 8192 active KV positions

GTX 1660 Ti, `mxji6o7k-h4-c6a71y`, private `2026-12-11_163417_combined`.
Use the `32bf091` synthetic protocol with active length 8192, retaining
eight 272 MiB KV banks and 64 MiB score scratch. Each bank holds the
four active heads contiguously at the front, zero padding after them.
The mask and head strides use 8192. This is a fixed synthetic length,
not a model configuration or a reconstruction of the Pelican request.

Same-process full-width control then candidate, then reverse order.
First / median of nine warm steps in ms including stream synchronization:

| Case | Forward | Reverse |
| --- | ---: | ---: |
| Eight serial passes | 355.6027 / 192.4388 | 191.1270 / 193.1913 |
| Batch control, eight | 65.7732 / 67.0514 | 65.1664 / 67.5399 |
| Candidate, one retained | 63.2898 / 65.1419 | 63.7536 / 65.6114 |
| Two | 63.9054 / 65.1325 | 64.1195 / 65.5931 |
| Three | 63.7600 / 65.0866 | 63.4436 / 65.6168 |
| Four | 63.7650 / 65.0794 | 64.0686 / 65.5785 |
| Five | 64.1997 / 65.1786 | 64.4861 / 65.6383 |
| Six | 63.3990 / 65.3537 | 64.2542 / 65.6936 |
| Seven | 63.7338 / 65.4790 | 64.0119 / 65.9123 |
| Eight | 62.8782 / 64.7562 | 62.8770 / 65.0904 |

The 3.42% / 3.63% reduction misses the >5% signal threshold. In five
separate full-width CUDA event samples per order, median Q4 projection
groups took 42.630 / 42.613 ms and Q8 value accumulation only 1.571 /
1.566 ms. Projection cost dominates here. All 144 retained attention
arrays matched the earlier 8192 serial bytes; all 18 projection and
recurrent fingerprint sets matched the mixed fixture. Admission showed
2158 MiB free device memory. Controller unloaded before and after,
131072 configured, marker hash unchanged.

Four retained positions leave just 1.59 / 1.09 ms before omitted costs
at 60 tok/s. The geometric seven-proposal sensitivity from `32bf091`
requires 77.85 / 78.08% conditional acceptance with zero extra cost,
82.61 / 82.80% with 10 ms, or 86.60 / 86.75% with 20 ms. These are
estimates, not draft observations. No live inference, actual layer
dependencies, production sampling, near-filled recall or promotion.

SHA-256:

- `results.json`: `d57a46c9162e77d6cb0d0667078a2d5aa595cd6ed9dadd51cea76ecddd055e2f`
- `raw.txt`: `cb600baef17a1f3122f06c5fbb6a5a60375475246203aea4549926f1942c6b99`
- `same_width_fixture.cu`: `8472f190213357d57264cd2c19ee22d7454e540a5c8a85d4d57a7748dc85b7f5`
- `control-0.txt`: `8e27be6cead8175d181dd7c0d59f7fc0b6cbc07a50e01078bcf349aa114ce174`
- `control-1.txt`: `f55934bb394892c47b838b20a934352693184529d5c74568f448e6068cf51579`

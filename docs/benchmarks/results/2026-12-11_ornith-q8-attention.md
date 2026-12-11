# GTX 1660 Ti: causal Q8 attention at long context

Subtask `mxjgxp6u-ed-g98ow2`. The installed MMQ build's CUDA backend
ran one synthetic attention layer. The Ornith header gives 16 query
heads, four KV heads, width 256 for keys and values, and full attention
every fourth layer. No model inference or recall test took place.

Use F32 queries and packed Q8_0 keys and values (scale 1/64 per
32-element block, signed integers from -100 through 100). FP16 masks
expose the causal prefix for each of the final eight queries, including
its own position. Query scale is 1/16. Both arms share KV storage.
A is one graph of eight single-query nodes. B is one eight-query node.
Time synchronous `ggml_backend_graph_compute` only, excluding data
setup, graph construction and readback. Run AB then BA in one process,
shorter length first. First call per position / median of nine warm
calls, in ms. These are not independent cold starts.

| KV positions | Order | A first / warm | B first / warm |
| ---: | --- | ---: | ---: |
| 8,192 | AB | 45.4340 / 1.9993 | 57.3225 / 0.8523 |
| 8,192 | BA | 2.0097 / 1.9982 | 0.9035 / 0.8843 |
| 131,072 | AB | 32.3408 / 27.5870 | 12.6293 / 12.1751 |
| 131,072 | BA | 24.7254 / 27.5987 | 10.6550 / 11.3129 |

Each arm was stable byte for byte between first and last calls and
across orders. Compare all 32,768 outputs to an independent CPU F64
calculation: regenerate the seeded inputs, group four query heads per
KV head, compute scaled QK transpose, mask, subtract row maxima, apply
normalized exponentials, then multiply by V. Errors are L2 difference
divided by L2 reference norm.

| KV positions | A vs CPU | B vs CPU | B vs A | Differing floats |
| ---: | ---: | ---: | ---: | ---: |
| 8,192 | 0.00484131 | 8.1790e-7 | 0.00484111 | 32,768 |
| 131,072 | 0.00482306 | 2.6552e-6 | 0.00482297 | 32,767 |

B was closer to the CPU reference but did not reproduce A exactly.
The earlier four-warp projection equality therefore cannot establish
whole-model greedy equality.

At 131,072, one layer holds 272 MiB of synthetic KV. Multiplying B's
warm medians by eight layers gives 97.40 / 90.50 ms. Adding the separate
mixed verifier's no-rejection medians gives 160.62 / 153.78 ms versus
133.33 ms available for eight committed tokens at 60 tok/s. This is
an illustrative sum, not a measured integrated step or a hardware bound.
It omits placement effects, other operators, drafting and sampling.
Prioritize reducing long-context attention cost and checking exact
target decisions before considering deployment.

Private run `2026-12-11_155932_attention` retained timing rows, GPU
outputs and CPU references. Controller remained unloaded at checks,
admission marker hashes matched. SHA-256 receipts:

- `results.json`: `75a5e5045e7fdd389ecc743a91d148349437bf584168bdc8367c5728e770f5b8`
- `attention.py`: `fb6c51c665c9cd73e1cb03964eaf0d2d8e8b999ba6b82f686b7d6a63c9e72341`

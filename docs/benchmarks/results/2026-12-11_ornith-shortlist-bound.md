# How much headroom does a small auxiliary classifier have?

`mxjk7v8g-od-xc6py9`. Candidate coverage permits a small classifier
experiment, but gives no evidence that the classifier can reach the
required accuracy. No neural weights trained in this screen.

Run `shortlist_bound.replay(train, test)` with the domain-specific
lists of tokenized documents from `b5ba3ec`. Freeze the top K by
frequency in at most the first 2M training IDs, low ID on ties.
The bigram predictor chooses the most frequent allowed continuation
of the previous ID in training, or the global mode if absent. Never
cross document boundaries. The oracle gets every in-list ID right.
As in `b5ba3ec`, take a pair whenever possible, counting a stranded
final ID as a single. This maximizes nonoverlapping pairs. Independent
direct ranking and dynamic programming matched 400 random arm checks.

| Domain / K | Bigram full / steps | Oracle full / steps | Bigram ms/ID F/R | Oracle ms/ID F/R |
| --- | ---: | ---: | ---: | ---: |
| Code 512 | 99514 / 386177 | 203670 / 282021 | 19.6071 / 20.0683 | 14.1909 / 14.3432 |
| Code 2048 | 102238 / 383453 | 222890 / 262801 | 19.4655 / 19.9186 | 13.1914 / 13.2867 |
| Code 8192 | 103635 / 382056 | 236933 / 248758 | 19.3928 / 19.8418 | 12.4612 / 12.5148 |
| Prose 512 | 45229 / 251824 | 113377 / 183676 | 20.9365 / 21.4734 | 15.1422 / 15.3488 |
| Prose 2048 | 46320 / 250733 | 126374 / 170679 | 20.8437 / 21.3754 | 14.0372 / 14.1807 |
| Prose 8192 | 47458 / 249595 | 138833 / 158220 | 20.7469 / 21.2731 | 12.9779 / 13.0610 |

Use `af91823` paired B medians, no draft cost above. At 0.5 ms extra
per visited step, full pairs must reach 50.26% / 52.57% for 60 IDs/s.
The 2048-way prose ceiling is 74.04%, versus 18.47% for bigrams.
These are different trajectories. No target acceptance measurement.

## CPU feasibility

NumPy 2.5.3, scipy-openblas, two OpenBLAS threads. Seed 0 FP32 standard
normal matrices X (256 by 128) and W (128 by 2048). Time XW, row-max
subtraction, exp and normalization, subtract one in column zero, then
multiply by transposed X and W for both gradients. First 11.59 ms;
100 subsequent batches median 4.07 ms and mean 4.20 ms. About 33 seconds
at that mean for the output stage of 2M examples. This excludes input
layers, updates and data movement outside the loop. A 128 by 2048
FP32 head needs 1 MiB, or 4 MiB with gradients and two Adam moments.

Next screen: a batched CPU context classifier with an additional
out-of-list label so rare targets remain supervised. Freeze labels
from training only. Keep published split boundaries; exact source
hash separation does not exclude shared boilerplate. No activation.
Controller unloaded and watchdog digest unchanged at both boundaries.

Private `2026-12-11_173120_shortlist/results.json` SHA-256:
`ed7ea0901ad7beda4eea01e7e27f18042460d0f3580e1f6b18e3248ef4f13d11`.

# Full-count backoff for one proposed ID

`mxjk1kjh-nu-cks892`. CPU-only screen with the document-disjoint
inputs of `8c91b3c`. Check manifest hashes, exclude exact train/test
duplicates and use the native tokenizer with zero weight tensors.
Reuse of the same evaluation documents makes this exploratory. No
held-out fitting, Pelican examples or target samples.

## Frozen predictor

Build `scripts/benchmarks/backoff_draft.cpp` with MSVC C++17 `/O2 /EHsc
/W4`. Supply the same length-prefixed decimal documents as retrieval.
Output is one line of predicted IDs per test document. Standard error
gives training seconds including parsing, then nanoseconds per document
for prediction, saving predictions in memory and indexing the committed
prefix. It excludes test input parsing, output and teardown.

Use up to two million training IDs separately per domain. At each start
consider suffixes of lengths 1 through 16, counting all within-document
continuations in training plus eight times the counts in the current
committed prefix. Never append the current reference ID until after
prediction. Reset local counts at every document boundary.

Starting at zero, update each score from shortest to longest suffix:
`(count + alpha * previous) / (total + alpha)`, where `alpha` is two
plus the number of distinct continuations. Use the lowest ID on a tie
and the training mode if no suffix matches. These are ranking scores.
The implementation expands the recurrence in reverse and only needs
the global bigram winner outside local and longer-match candidates.
Direct shortest-first scans reproduced 220 predictions. Altering the
current and future IDs at 80 starts preserved all decisions through
the edit point. Repeating the original document confirmed reset.

## Paired verifier cost

Use `af91823` interleaved B warm medians at 8192 active positions
with 131072 capacity. A miss costs 24.7820 / 25.53825 ms, a full
pair 24.3074 / 24.3796 ms (forward / reverse). For full-pair share
`p` of visited steps, divide `(1-p)*miss + p*full` by `1+p`.
Reaching 16.667 ms/ID needs 47.34% / 49.77% full pairs before other
costs. Compare the old draft's first proposal only. Exclude document
finals from all-start hit rates since the prior trace censors them;
charge a visited final ID as one retained position in both arms.

## Results

| Domain / draft | Nonfinal hits | Full pairs / steps | Full share | Forward / reverse ms per ID |
| --- | ---: | ---: | ---: | ---: |
| Code retrieval | 266832 / 485605 | 159188 / 326503 | 48.76% | 16.5040 / 16.7882 |
| Code backoff | 284572 / 485605 | 164977 / 320714 | 51.44% | 16.2030 / 16.4700 |
| Prose retrieval | 83146 / 296991 | 60480 / 236573 | 25.57% | 19.6398 / 20.1028 |
| Prose backoff | 86687 / 296991 | 62860 / 234193 | 26.84% | 19.4374 / 19.8889 |

First-hit counts improved on 83 of 86 code documents and 53 of 62
prose articles (two prose ties). An independent greedy scan using
nonoverlapping two-character matches and raw CUDA medians reproduced
all step counts and eight costs. Even granting advance knowledge to
pick whichever draft matches at each start, prose yields only 68370
full pairs in 228683 steps, or 18.9689 / 19.3937 ms/ID. Taking a
possible pair immediately is optimal here: it can displace at most
one adjacent pair, and all full pairs have the same price.

Code fit took 0.7071 s for 1862034 IDs and prose 1.8189 s for 2000000.
All-start CPU prediction and history update averaged 109.36 and 60.38
microseconds/ID respectively. Charging this entire cost gives code
16.3123 / 16.5793 and prose 19.4978 / 19.9492 ms/ID. Code has little
margin; prose misses even before CPU costs. The code result also trails
the mixed-width confidence policy in `af91823`. These are reference
matches and synthetic costs, not sustained Ornith throughput. No live
sampling, model load or guard change; both boundaries were unloaded.

Private `2026-12-11_172601_backoff` SHA-256 receipts:

- `results.json`: `0f6672d46afd61e335154761ff01909f8bc302139474cf94131d03b9ae56eb5b`
- `code.lengths`: `f4583ca8f4a49340345626ce4415af31e06097bf146a36565949d06e652cccf6`
- `prose.lengths`: `ed78043590b6bb219356930a40b06e45e0b466bb4eccc197b4d126a4efccf38c`

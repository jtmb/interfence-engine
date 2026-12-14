"""Calibrate a tiny backoff draft on captured real Ornith token IDs."""
import json
import sys
from collections import Counter
from pathlib import Path

batch = Path(sys.argv[1])
traces = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(batch.glob('trace-*.json'))]
assert len(traces) == 6 and all(t['settings'] == traces[0]['settings'] for t in traces)
indices = [t['index'] for t in traces]
assert indices == list(range(6)), indices
holdout = {1, 4}
train = [t for t in traces if t['index'] not in holdout]
test = [t for t in traces if t['index'] in holdout]

pairs = Counter()
unigram = Counter()
for t in train:
    ids = t['tokens']
    for prev, nxt in zip(ids, ids[1:]):
        pairs[(prev, nxt)] += 1
        unigram[prev] += 1
    unigram[ids[-1]] += 1
# Most frequent successor; ties go to the lower token ID.
best = {}
for (ctx, nxt), weight in pairs.items():
    if ctx not in best or (weight, -nxt) > (best[ctx][1], -best[ctx][0]):
        best[ctx] = (nxt, weight)
fallback = max(unigram.items(), key=lambda item: (item[1], -item[0]))[0]

hits = total = 0
per_kind = {}
for t in test:
    kind = t['kind']
    h = n = 0
    ids = t['tokens']
    for prev, nxt in zip(ids, ids[1:]):
        guess = best[prev][0] if prev in best else fallback
        h += guess == nxt
        n += 1
    per_kind[t['index']] = (kind, h, n)
    hits += h
    total += n
accuracy = hits / total
print('holdout accuracy', hits, total, round(accuracy, 4), {k: (v[0], round(v[1] / v[2], 4)) for k, v in per_kind.items()})

# Re-price width-eight verification with the measured synthetic costs:
# serial 8 tokens 414.7581 ms, combined batch 130.9146 ms (reviewed artifacts).
serial8, verify8 = 414.7581, 130.9146
serial_token = serial8 / 8
for p in sorted({0.2, 0.3, accuracy, 0.5, 0.6, 0.7, 0.72, 0.8}):
    accepted = sum(p ** i for i in range(1, 9))
    new = 1 + accepted
    cost = verify8 / new
    print(f'p={p:.4f} new_tokens={new:.3f} ms_per_new={cost:.2f} serial_ms={serial_token:.2f} '
          f'ratio={cost / serial_token:.2f}')

"""Calibrate a tiny backoff draft on captured real Ornith token IDs."""
import json
import sys
from collections import Counter
from pathlib import Path

batch = Path(sys.argv[1])
traces = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(batch.glob('trace-*.json'))]
assert len(traces) == 6 and all(t['settings'] == traces[0]['settings'] for t in traces)
holdout = {1, 4}
train = [t for i, t in enumerate(traces) if i not in holdout]
test = [(i, t) for i, t in enumerate(traces) if i in holdout]

pairs = Counter()
unigram = Counter()
for t in train:
    ids = t['tokens']
    for prev, nxt in zip(ids, ids[1:]):
        pairs[(prev, nxt)] += 1
        unigram[prev] += 1
    unigram[ids[-1]] += 1
best = {ctx: max(((n, w) for (c, n), w in pairs.items() if c == ctx), default=None)
        for ctx in {c for c, _ in pairs}}

hits = total = 0
per_kind = {}
for i, t in test:
    kind = t['kind']
    h = n = 0
    ids = t['tokens']
    for prev, nxt in zip(ids, ids[1:]):
        guess = best.get(prev)
        guess = guess[0] if guess else unigram.most_common(1)[0][0]
        h += guess == nxt
        n += 1
    per_kind[i] = (kind, h, n)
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

"""Backoff order sensitivity on captured real Ornith token IDs."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

batch = Path(sys.argv[1])
traces = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(batch.glob('trace-*.json'))]
assert len(traces) == 6 and all(t['settings'] == traces[0]['settings'] for t in traces)
assert [t['index'] for t in traces] == list(range(6))
holdout = {1, 4}
train = [t for t in traces if t['index'] not in holdout]
test = [t for t in traces if t['index'] in holdout]

unigram = Counter()
counts = defaultdict(Counter)
for t in train:
    ids = t['tokens']
    for i, nxt in enumerate(ids):
        unigram[nxt] += 1
        for order in range(1, 5):
            if i >= order:
                counts[tuple(ids[i - order:i])][nxt] += 1
fallback = max(unigram.items(), key=lambda item: (item[1], -item[0]))[0]


def top(context, order):
    for size in range(min(order, len(context)), 0, -1):
        table = counts.get(tuple(context[-size:]))
        if table:
            return max(table.items(), key=lambda item: (item[1], -item[0]))[0]
    return fallback


results = {}
for order in range(1, 5):
    hits = total = 0
    for t in test:
        ids = t['tokens']
        for i, nxt in enumerate(ids[1:], start=1):
            hits += top(ids[:i], order) == nxt
            total += 1
    results[order] = hits / total
    print(order, hits, total, round(hits / total, 4))

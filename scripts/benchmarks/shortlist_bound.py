"""Offline coverage and ideal fixed-pair retention for training-only shortlists."""
from collections import Counter


def replay(train, test, sizes=(512, 2048, 8192), limit=2_000_000):
    freq, pairs = Counter(), Counter()
    for doc in train:
        row = doc[:limit]
        freq.update(row)
        pairs.update(zip(row, row[1:]))
        limit -= len(row)
        if not limit:
            break
    ranked = sorted(freq, key=lambda token: (-freq[token], token))
    if not ranked or not any(len(row) > 1 for row in test):
        raise ValueError("Need training IDs and at least one test pair")
    result = {}
    for size in sizes:
        allowed = set(ranked[:size])
        winners = {}
        for (prev, token), count in pairs.items():
            if token in allowed:
                winners[prev] = max(winners.get(prev, (0, 0)), (count, -token))
        totals = {}
        for oracle in (False, True):
            hits = full = steps = 0
            for doc in test:
                skip = False
                for i, token in enumerate(doc):
                    guess = -winners.get(doc[i-1], (0, -ranked[0]))[1] if i else ranked[0]
                    match = i+1 < len(doc) and (token in allowed if oracle else token == guess)
                    hits += match
                    if skip:
                        skip = False
                        continue
                    steps += 1
                    full += match
                    skip = match
            totals["oracle" if oracle else "bigram"] = dict(hits=hits, full=full, steps=steps)
        result[size] = totals
    return result

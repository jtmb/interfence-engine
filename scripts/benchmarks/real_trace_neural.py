"""Small neural next-token draft on captured real Ornith IDs."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

batch = Path(sys.argv[1])
traces = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(batch.glob('trace-*.json'))]
assert len(traces) == 6 and [t['index'] for t in traces] == list(range(6))
holdout = {1, 4}
train = [t for t in traces if t['index'] not in holdout]
test = [t for t in traces if t['index'] in holdout]

vocab = sorted({tok for t in train for tok in t['tokens']})
index = {tok: i for i, tok in enumerate(vocab)}
V = len(vocab)
unigram = Counter(tok for t in train for tok in t['tokens'])
fallback = max(unigram.items(), key=lambda item: (item[1], -item[0]))[0]
CTX = 4

counts = defaultdict(Counter)
for t in train:
    ids = t['tokens']
    for i, nxt in enumerate(ids):
        for order in range(1, CTX + 1):
            if i >= order:
                counts[tuple(ids[i - order:i])][nxt] += 1


def backoff(ids, i):
    for size in range(min(CTX, i), 0, -1):
        table = counts.get(tuple(ids[i - size:i]))
        if table:
            return max(table.items(), key=lambda item: (item[1], -item[0]))[0]
    return fallback


xs, ys = [], []
for t in train:
    ids = t['tokens']
    for i in range(CTX, len(ids)):
        ctx = ids[i - CTX:i]
        if all(c in index for c in ctx) and ids[i] in index:
            xs.append([index[c] for c in ctx])
            ys.append(index[ids[i]])
X = np.array(xs)
Y = np.array(ys)
rng = np.random.default_rng(1949)
EMB = 32
HID = 128
E = rng.standard_normal((V, EMB)) * 0.1
W1 = rng.standard_normal((CTX * EMB, HID)) * 0.05
b1 = np.zeros(HID)
W2 = rng.standard_normal((HID, V)) * 0.01
b2 = np.zeros(V)
params = [E, W1, b1, W2, b2]
mom = [np.zeros_like(p) for p in params]
vel = [np.zeros_like(p) for p in params]
lr, beta1, beta2 = 0.01, 0.9, 0.999
for step in range(1, 1501):
    idx = rng.permutation(len(X))
    xb, yb = X[idx], Y[idx]
    emb = E[xb]
    flat = emb.reshape(len(xb), -1)
    h = np.tanh(flat @ W1 + b1)
    logits = h @ W2 + b2
    logits -= logits.max(axis=1, keepdims=True)
    probs = np.exp(logits)
    probs /= probs.sum(axis=1, keepdims=True)
    loss = -np.log(probs[np.arange(len(yb)), yb] + 1e-12).mean()
    dlogits = probs
    dlogits[np.arange(len(yb)), yb] -= 1
    dlogits /= len(yb)
    grads = [None] * 5
    grads[3] = h.T @ dlogits
    grads[4] = dlogits.sum(axis=0)
    dh = (dlogits @ W2.T) * (1 - h * h)
    grads[1] = flat.T @ dh
    grads[2] = dh.sum(axis=0)
    demb = (dh @ W1.T).reshape(len(xb), CTX, EMB)
    grads[0] = np.zeros_like(E)
    np.add.at(grads[0], xb, demb)
    for p, g, m, v in zip(params, grads, mom, vel):
        m *= beta1
        m += (1 - beta1) * g
        v *= beta2
        v += (1 - beta2) * g * g
        p -= lr * (m / (1 - beta1 ** step)) / (np.sqrt(v / (1 - beta2 ** step)) + 1e-8)
    if step % 300 == 0:
        print('step', step, 'loss', round(float(loss), 4))


def neural(ids, i):
    if i < CTX:
        return fallback
    ctx = ids[i - CTX:i]
    if not all(c in index for c in ctx):
        return fallback
    e = E[[index[c] for c in ctx]].reshape(1, -1)
    logits = (np.tanh(e @ W1 + b1) @ W2 + b2)[0]
    return vocab[int(logits.argmax())]


hits = {'neural': 0, 'backoff': 0}
total = 0
for t in test:
    ids = t['tokens']
    for i in range(1, len(ids)):
        hits['neural'] += neural(ids, i) == ids[i]
        hits['backoff'] += backoff(ids, i) == ids[i]
        total += 1
print(json.dumps({'vocab': V, 'train_positions': int(len(X)), 'holdout_positions': total,
                  'neural': round(hits['neural'] / total, 4),
                  'backoff': round(hits['backoff'] / total, 4)}))

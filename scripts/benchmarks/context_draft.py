"""A separate CPU next-ID classifier for offline prefix replay."""
from collections import Counter

import numpy as np


def examples(docs, labels):
    rank = {token: i for i, token in enumerate(labels)}
    other = len(labels)
    rows = []
    for doc in docs:
        if len(doc):
            ids = np.fromiter((rank.get(t, other) for t in doc), np.int32)
            padded = np.pad(ids, (6, 0), constant_values=other+1)
            rows.append(np.lib.stride_tricks.sliding_window_view(padded, 7))
    return np.concatenate(rows)


def forward(x, weights):
    embedding, w, b, head, bias = weights
    flat = embedding[x].reshape(len(x), -1)
    hidden = np.maximum(flat @ w + b, 0)
    return flat, hidden, hidden @ head + bias


def gradients(batch, weights):
    embedding, w, _, head, _ = weights
    x = batch[:, :-1]
    flat, hidden, logits = forward(x, weights)
    logits -= logits.max(axis=1, keepdims=True)
    np.exp(logits, out=logits)
    logits /= logits.sum(axis=1, keepdims=True)
    logits[np.arange(len(x)), batch[:, -1]] -= 1
    logits /= len(x)
    dh = (logits @ head.T) * (hidden > 0)
    de = np.zeros_like(embedding)
    np.add.at(de, x, (dh @ w.T).reshape(*x.shape, embedding.shape[1]))
    return de, flat.T @ dh, dh.sum(axis=0), hidden.T @ logits, logits.sum(axis=0)


def fit(train):
    remaining = 2_000_000
    docs = []
    for doc in train:
        docs.append(doc[:remaining])
        remaining -= len(docs[-1])
        if not remaining:
            break
    freq = Counter(t for doc in docs for t in doc)
    labels = sorted(freq, key=lambda t: (-freq[t], t))[:2048]
    data = examples(docs, labels)
    rng = np.random.default_rng(63)
    rng.shuffle(data)
    out = len(labels)+1
    weights = [rng.normal(0, scale, shape).astype(np.float32) for shape, scale in
               [((out+1, 32), 0.1), ((192, 128), (2/192)**0.5), (128, 0),
                ((128, out), 128**-0.5), (out, 0)]]
    first = [np.zeros_like(w) for w in weights]
    second = [np.zeros_like(w) for w in weights]
    for step, i in enumerate(range(0, len(data), 512), 1):
        grads = gradients(data[i:i+512], weights)
        for w, m, v, g in zip(weights, first, second, grads):
            m *= 0.9
            m += 0.1*g
            v *= 0.999
            v += 0.001*g*g
            w -= (0.003/(1-0.9**step))*m/(np.sqrt(v/(1-0.999**step))+1e-8)
    if not all(np.isfinite(w).all() for w in weights):
        raise ArithmeticError("Nonfinite classifier")
    return labels, weights


def predict(contexts, weights):
    # OTHER is an aggregate class, never an individual token proposal.
    return forward(contexts, weights)[2][:, :-1].argmax(axis=1)

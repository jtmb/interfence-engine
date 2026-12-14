"""Synthetic inputs and exactness gate for q8_attention_reuse.cu (not a model runner)."""
import ctypes
import hashlib
import statistics

import numpy as np


# The retained single-query result from the 2026-12-11 Q8 attention screen.
SERIAL_SHA256 = "264b7c1c465ec26ab79d0075b21b2235df5f44eec13e36317153c43f219b14e0"


def inputs():
    """Recreate the causal last-eight fixture in the original RNG draw order."""
    length = 131072
    rng = np.random.default_rng(1949 + length)
    query = rng.standard_normal((16, 8, 256), dtype="<f4")
    mask = np.zeros((8, length), dtype="<f2")
    for i in range(8):
        mask[i, length - 7 + i:] = -np.inf

    def packed():
        data = np.empty((4, length, 8, 34), dtype="i1")
        for head in range(4):
            data[head] = rng.integers(-100, 101, size=data[head].shape, dtype="i1")
        data[..., :2] = np.array([1 / 64], dtype="<f2").view("i1")
        return data

    return query, packed(), packed(), mask


def measure(library):
    """Call the freshly built probe in an admitted, bounded worker process."""
    tensors = inputs()
    outputs = np.empty((4, 2, 8 * 16 * 256), dtype="<f4")
    times = np.empty((4, 10), dtype="<f8")
    library.measure.argtypes = [ctypes.c_void_p] * 6
    library.measure.restype = ctypes.c_int
    splits = library.measure(*(x.ctypes.data for x in (*tensors, outputs, times)))
    if splits <= 1:
        raise RuntimeError(f"Device, memory or partition precondition failed ({splits})")
    if not np.isfinite(times).all() or times.min() <= 0 or not np.isfinite(outputs).all():
        raise ValueError("Invalid timing or result")
    hashes = [[hashlib.sha256(row).hexdigest() for row in pair] for pair in outputs]
    return {
        "splits": splits,
        "times": times.tolist(),
        "warm_ms": [statistics.median(t[1:]) for t in times],
        "output_sha256": hashes,
        "serial_exact": all(h == SERIAL_SHA256 for pair in hashes for h in pair),
    }, outputs

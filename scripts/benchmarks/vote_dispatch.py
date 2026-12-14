"""Choose width from frozen draft votes, before observing the target IDs."""
import numpy as np


def widths(shares, costs):
    """Rows are seven conditional vote fractions. Costs use (width, retained)."""
    if shares.ndim != 2 or shares.shape[1] != 7 or not np.all((shares >= 0) & (shares <= 1)):
        raise ValueError("Expected seven vote shares in [0, 1]")
    survival = np.cumprod(np.minimum(shares, 0.95), axis=1)
    choices = [1, 2, 8]
    rates = []
    for w in choices:
        # P(retained >= k) includes the correction or bonus at k=1.
        tail = np.column_stack((np.ones(len(shares)), survival[:, :w-1]))
        mass = -np.diff(tail, axis=1, append=0.0)
        prices = [costs[w, k] for k in range(1, w+1)]
        rates.append((mass * prices).sum(axis=1) / tail.sum(axis=1))
    return np.take(choices, np.argmin(rates, axis=0))

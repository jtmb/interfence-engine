"""Clairvoyant dispatch lower cost under a fixed table of step times."""
from math import isfinite


def minimum_cost(advances, medians):
    """Use serial (eight-pass median / 8) or any available verified prefix.

    advances[i] includes the correction/bonus, capped at document end.
    Omit draft, routing and other costs to favor the speculative path.
    """
    if len(medians) != 9 or any(not isfinite(t) or t <= 0 for t in medians):
        raise ValueError("Expected positive serial and prefix medians")
    size = len(advances)
    costs = [0.0] * (size + 1)
    for i in range(size - 1, -1, -1):
        length = advances[i]
        if type(length) is not int or not 1 <= length <= min(8, size-i):
            raise ValueError("Invalid reference advance")
        best = medians[0] / 8 + costs[i+1]
        for take in range(1, length+1):
            best = min(best, medians[take] + costs[i+take])
        costs[i] = best
    return costs[0]

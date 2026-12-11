"""Compare a hit-streak selector with fixed widths and a clairvoyant bound."""
import argparse
import json
from collections import Counter
from math import isfinite
from pathlib import Path

from draft_dispatch_bound import minimum_cost


def choose(streak):
    return 8 if streak >= 4 else 2 if streak else 1


def decisions(row, fixed=None):
    """Yield (width, retained) using only preceding first-ID hits to choose."""
    pos = streak = 0
    while pos < len(row):
        width = fixed or choose(streak)
        retained = min(width, row[pos])
        yield width, retained
        # Shadow proposals at each newly committed start. An advance > 1
        # flags a correct first prediction (except an irrelevant final ID).
        for i in range(pos, pos + retained):
            streak = streak + 1 if row[i] > 1 else 0
        pos += retained


def prices(cases, order):
    rows = [c for c in cases if c["order"] == order]
    costs = {(c["width"], c["n"]): c["median"] for c in rows}
    expected = {(1, 0)} | {(w, n) for w in (2, 8) for n in range(1, w + 1)}
    if len(rows) != len(expected) or costs.keys() != expected:
        raise ValueError("Incomplete or duplicate width table")
    if not all(isfinite(ms) and ms > 0 for ms in costs.values()):
        raise ValueError("Invalid timing")
    costs[1, 1] = costs.pop((1, 0)) / 8
    return costs


def compare(docs, cases):
    total = sum(map(len, docs))
    if not total or any(not 1 <= n <= min(8, len(row) - i)
                        for row in docs for i, n in enumerate(row)):
        raise ValueError("Invalid all-start trajectory")
    counts = {str(w or "causal"): Counter(
        step for row in docs for step in decisions(row, w)
    ) for w in (1, 2, 8, None)}
    report = {"ids": total, "documents": len(docs), "orders": []}
    for order in (0, 1):
        costs = prices(cases, order)
        table = [8 * costs[1, 1]] + [
            min(ms for (_, kept), ms in costs.items() if kept == n)
            for n in range(1, 9)
        ]
        ideal = sum(minimum_cost(row, table) for row in docs) / total
        result = {"ideal": ideal}
        for name, hist in counts.items():
            if sum(n * count for (_, n), count in hist.items()) != total:
                raise ValueError("Incomplete coverage")
            result[name] = sum(costs[key] * count for key, count in hist.items()) / total
        report["orders"].append(result)
    report["causal_counts"] = {f"{w}:{n}": count for (w, n), count in counts["causal"].items()}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lengths", type=Path)
    parser.add_argument("timings", type=Path)
    args = parser.parse_args()
    receipt = json.loads(args.timings.read_bytes())
    if receipt.get("complete") is not True or len(receipt["cases"]) != 22:
        raise ValueError("Incomplete timing run")
    trajectories = [list(map(int, line)) for line in args.lengths.read_text().splitlines()]
    print(json.dumps(compare(trajectories, receipt["cases"]), indent=2))

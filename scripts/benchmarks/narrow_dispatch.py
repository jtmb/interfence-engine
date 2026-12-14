"""Price a hypothetical flat-cost narrow batch alongside serial and width eight."""
import argparse
import json
from pathlib import Path

from draft_dispatch_bound import minimum_cost


def screen(documents, table, width):
    if width not in (2, 4):
        raise ValueError("Expected width two or four")
    size = sum(map(len, documents))
    if not size:
        raise ValueError("Empty reference")

    def per_id(price):
        # Allow the narrow batch to commit any available prefix up to width.
        costs = list(table)
        for i in range(1, width + 1):
            costs[i] = min(costs[i], price)
        return sum(minimum_cost(doc, costs) for doc in documents) / size

    target = 1000 / 60
    serial = table[0] / 8
    result = {"serial_ms": serial, "equal_price_ms_per_id": per_id(serial)}
    low, high = 0.0, max(table[1:width+1])
    if per_id(high) <= target:
        return dict(result, status="already affordable")
    # A free verifier can advance at least one position everywhere.
    while high - low > 0.0001:
        mid = (low + high) / 2
        if per_id(mid) <= target:
            low = mid
        else:
            high = mid
    return dict(result, status="bounded", feasible_ms=low, infeasible_ms=high)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lengths", type=Path, help="One all-start digit string per document")
    parser.add_argument("combined", type=Path, help="Combined verifier results JSON")
    args = parser.parse_args()
    docs = [list(map(int, row)) for row in args.lengths.read_text().splitlines()]
    cases = json.loads(args.combined.read_bytes())["cases"]
    for order in (0, 1):
        rows = sorted((c for c in cases if c["order"] == order), key=lambda c: c["n"])
        if [c["n"] for c in rows] != list(range(9)):
            raise ValueError("Missing or duplicate verifier position")
        for width in (2, 4):
            metrics = screen(docs, [c["median"] for c in rows], width)
            print(json.dumps(dict(order=order, width=width, **metrics)), flush=True)

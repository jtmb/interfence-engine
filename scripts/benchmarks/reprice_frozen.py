"""Reprice saved width decisions without consulting confidence or refitting."""
import argparse
import json
from collections import Counter
from pathlib import Path

from causal_dispatch import prices


def histogram(documents, widths):
    if sum(map(len, documents)) != len(widths) or not widths:
        raise ValueError("Expected one width per reference position")
    if any(w not in (1, 2, 8) for w in widths):
        raise ValueError("Unexpected verification width")
    counts = Counter()
    offset = 0
    for row in documents:
        if any(ch not in "12345678" or int(ch) > len(row)-i for i, ch in enumerate(row)):
            raise ValueError("Invalid document advance")
        pos = 0
        while pos < len(row):
            width = widths[offset + pos]
            kept = min(width, int(row[pos]))
            counts[width, kept] += 1
            pos += kept
        offset += pos
    return counts


def reprice(counts, receipt):
    if receipt.get("complete") is not True or len(receipt["cases"]) != 26:
        raise ValueError("Expected complete paired attention comparison")
    total = sum(n * steps for (_, n), steps in counts.items())
    for order in (0, 1):
        row = {}
        for flag, name in enumerate(("serial_attention", "paired_attention")):
            cases = [c for c in receipt["cases"] if c["width"] != 2 or c["reuse"] == flag]
            table = prices(cases, order)
            row[name] = sum(table[key] * steps for key, steps in counts.items()) / total
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lengths", type=Path)
    parser.add_argument("widths", type=Path)
    parser.add_argument("timing", type=Path)
    args = parser.parse_args()
    counts = histogram(args.lengths.read_text().splitlines(), args.widths.read_bytes())
    print(json.dumps(list(reprice(counts, json.loads(args.timing.read_bytes()))), indent=2))

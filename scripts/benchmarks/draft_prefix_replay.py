"""Offline frozen n-gram proposals against independent token sequences."""
from collections import Counter
from statistics import median
from time import perf_counter_ns
from types import MappingProxyType


def fit(documents, limit=250_000):
    """Train only on the supplied documents. Never cross document boundaries."""
    counts = Counter()
    used = 0
    for doc in documents:
        for i, token in enumerate(doc[:limit - used]):
            for length in range(min(i, 4) + 1):
                counts[tuple(doc[i-length:i]), token] += 1
            used += 1
        if used == limit:
            break
    if not used:
        raise ValueError("No training tokens")
    best = {}
    for (context, token), count in counts.items():
        previous = best.get(context)
        if previous is None or (count, -token) > (counts[context, previous], -previous):
            best[context] = token
    return MappingProxyType(best), used


def propose(model, history):
    context = tuple(history)
    proposal = []
    for _ in range(7):
        suffix = context
        while suffix and suffix not in model:
            suffix = suffix[1:]
        token = model[suffix]
        proposal.append(token)
        context = (*context[-3:], token)
    return proposal


def copy_suffix(history):
    """Use only past tokens; one Unicode code point per native ID for exact search."""
    if len(history) < 11:
        return None
    packed = "".join(map(chr, history))
    for size in range(min(16, len(history)-7), 3, -1):
        at = packed.rfind(packed[-size:], 0, len(history)-7)
        if at >= 0:
            return history[at+size:at+size+7]
    return None


def replay(model, documents, budgets, *, copy=False):
    """Charge the measured median for each realized step, including short tails."""
    lengths = [0] * 8
    matched = [0] * 7
    eligible = [0] * 7
    timings = []
    tokens = copies = 0
    for doc in documents:
        pos = 0
        tokens += len(doc)
        while pos < len(doc):
            start = perf_counter_ns()
            draft = copy_suffix(doc[max(0, pos-4096):pos]) if copy else None
            if draft is None:
                draft = propose(model, doc[max(0, pos-4):pos])
            else:
                copies += 1
            timings.append(perf_counter_ns() - start)
            accepted = 0
            for i, token in enumerate(draft):
                if pos+i >= len(doc):
                    break
                eligible[i] += 1
                if token != doc[pos+i]:
                    break
                matched[i] += 1
                accepted += 1
            advance = min(accepted+1, len(doc)-pos)
            lengths[advance-1] += 1
            pos += advance
    if not tokens or tokens != sum(i*n for i, n in enumerate(lengths, 1)):
        raise ValueError("Invalid replay accounting")
    draft_ms = sum(timings)/1e6
    steps = len(timings)
    return {
        "tokens": tokens, "steps": steps, "retained": lengths, "copies": copies,
        "matched": matched, "eligible": eligible, "tokens_per_step": tokens/steps,
        "draft_ms": draft_ms, "first_us": timings[0]/1000,
        "mean_us": draft_ms*1000/steps, "median_us": median(timings)/1000,
        "p95_us": sorted(timings)[(95*steps-1)//100]/1000,
        "budget_ms_per_step": tokens*1000/(60*steps),
        "cost_ms_per_step": {
            name: (draft_ms + sum(count*costs[n] for n, count in enumerate(lengths, 1)))/steps
            for name, costs in budgets.items()
        },
    }

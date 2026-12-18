"""Metrics over paired meals, using exact normalized name multisets."""

import re
from collections import Counter
from statistics import mean


def measures(meal):
    return dict(grams=sum(i.grams for i in meal.items), **meal.totals())


def names(meal):
    return Counter(
        tuple(sorted(re.findall(r"[^\W_]+", i.name.casefold()))) for i in meal.items
    )


def evaluate(pairs):
    pairs = list(pairs)
    if not pairs or any(not ref.items for _, ref in pairs):
        raise ValueError("Supply at least one pair with a nonempty reference")
    rows = [(measures(a), measures(b)) for a, b in pairs]
    errors = {k: [abs(a[k] - b[k]) for a, b in rows] for k in rows[0][0]}
    result = {k: mean(values) for k, values in errors.items()}
    wape = {}
    for k, values in errors.items():
        total = sum(b[k] for a, b in rows)
        wape[k] = sum(values) / total if total else None
    tp = count = expected = correct = 0
    for a, b in pairs:
        left, right = names(a), names(b)
        correct += left == right
        tp += sum((left & right).values())
        count += len(a.items)
        expected += len(b.items)
    adjusted = [
        abs(a["kcal"] * b["grams"] / a["grams"] - b["kcal"])
        for a, b in rows
        if a["grams"]
    ]
    result.update(
        kcal_at_reference_weight=mean(adjusted) if adjusted else None,
        wape=wape,
        accuracy=correct / len(pairs),
        precision=tp / count if count else 0,
        recall=tp / expected,
        f1=2 * tp / (count + expected),
    )
    return result

import csv
from pathlib import Path
from statistics import median


def summary():
    with Path(__file__).with_name("pilot.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    weights = [float(r["grams"]) for r in rows]
    tokens = [int(r["input"]) + int(r["output"]) for r in rows]
    return {
        "runs": len(rows),
        "min_g": min(weights),
        "median_g": median(weights),
        "max_g": max(weights),
        "min_tokens": min(tokens),
        "max_tokens": max(tokens),
        "total_tokens": sum(tokens),
    }


if __name__ == "__main__":
    print(summary())

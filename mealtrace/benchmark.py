"""Offline evaluation of saved predictions and explicitly enabled live runs."""

import json
import math
from pathlib import Path
from statistics import mean
from time import perf_counter

from .analyzer import MealAnalyzer
from .core import Usage, from_items
from .evaluation import evaluate
from .prompts import VERSION


def load(path):
    path = Path(path)
    if path.is_dir():
        path = path / "cases.jsonl"
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Provide unique case IDs in a nonempty dataset")
    cases = []
    for row in rows:
        ref = from_items(row["reference"], duplicates="keep")
        if not ref.items:
            raise ValueError("Empty reference")
        cases.append((row, ref))
    return cases


def benchmark(cases, model, *, analyzer=None, repeat=1, images=None):
    if repeat < 1 or not cases:
        raise ValueError("No trials")
    trials = []
    pairs = []
    for row, ref in cases:
        for index in range(repeat):
            usage = None
            elapsed = None
            record = {"id": row["id"], "trial": index + 1}
            try:
                if analyzer is None:
                    prediction = row["predictions"][model]
                    if "usage" in prediction:
                        usage = Usage(**prediction["usage"])
                    elapsed = prediction.get("latency_ms")
                    if elapsed is not None and (
                        type(elapsed) not in (int, float)
                        or not math.isfinite(elapsed)
                        or elapsed < 0
                    ):
                        elapsed = None
                        raise ValueError("Invalid latency")
                    meal = from_items(prediction["items"], usage=usage or Usage())
                else:
                    start = perf_counter()
                    try:
                        meal = analyzer.analyze(
                            *(images or {}).get(row["id"], []),
                            text=row.get("text", ""),
                            mode=row.get("mode", "meal"),
                        )
                        usage = meal.usage
                    finally:
                        elapsed = round((perf_counter() - start) * 1000, 3)
                if meal.items:
                    pairs.append((meal, ref))
                    record["status"] = "partial" if meal.issues else "ok"
                    record["metrics"] = evaluate([(meal, ref)])
                    record["warnings"] = meal.warnings
                else:
                    record["status"] = "empty"
            except Exception as exc:
                usage = getattr(exc, "usage", usage)
                record.update(status="error", error=type(exc).__name__)
            record.update(tokens=usage.total if usage else None, latency_ms=elapsed)
            trials.append(record)
    times = [t["latency_ms"] for t in trials if t["latency_ms"] is not None]
    return dict(
        model=model,
        version=VERSION if analyzer else "offline",
        attempts=len(trials),
        failure_rate=1 - len(pairs) / len(trials),
        partial_count=sum(t["status"] == "partial" for t in trials),
        known_tokens=sum(t["tokens"] or 0 for t in trials),
        unknown_usage=sum(t["tokens"] is None for t in trials),
        mean_latency_ms=mean(times) if times else None,
        metrics=evaluate(pairs) if pairs else None,
        trials=trials,
    )


def compare(path, models=None, *, live=False, repeat=1, image_root=None):
    cases = load(path)

    images = {}
    if image_root and not live:
        raise ValueError("An image directory requires live mode")
    if live:
        if not models:
            raise ValueError("Specify models")
        for row, _ in cases:
            files = row.get("photos", [])
            if (
                not isinstance(files, list)
                or len(files) > 3
                or (files and not image_root)
            ):
                raise ValueError("Specify an image directory for photo cases")
            if not files and not row.get("text", "").strip():
                raise ValueError("Missing live input")
            for name in files:
                root = Path(image_root).resolve(strict=True)
                photo = (root / name).resolve(strict=True)
                if (
                    not photo.is_relative_to(root)
                    or not photo.is_file()
                    or photo.suffix.lower() not in (".jpeg", ".jpg", ".png", ".webp")
                ):
                    raise ValueError("Unexpected photo path")
                images.setdefault(row["id"], []).append(photo)
    else:
        available = sorted({m for row, _ in cases for m in row["predictions"]})
        models = models or available
        if not models or set(models) - set(available) or repeat != 1:
            raise ValueError(
                "Use saved model names and one repetition for offline evaluation"
            )
    return [
        benchmark(
            cases,
            m,
            analyzer=MealAnalyzer(m) if live else None,
            repeat=repeat,
            images=images,
        )
        for m in models
    ]

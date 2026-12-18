"""Command line entry point."""

import argparse
import csv
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .analyzer import MealAnalyzer
from .benchmark import compare


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mealtrace")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser(
        "analyze", help="Send text or photos to the API. Charges may apply."
    )
    a.add_argument("photos", nargs="*")
    a.add_argument("--text", default="")
    a.add_argument("--model", default="gpt-5.4-mini")
    a.add_argument("--language", choices=["en", "ru"], default="en")
    a.add_argument("--mode", choices=["meal", "ingredients", "label"], default="meal")
    a.add_argument("--database", choices=["openfoodfacts", "usda", "fatsecret"])
    a.add_argument("--format", choices=["json", "text"], default="text")
    for name in ("benchmark", "compare"):
        cmd = sub.add_parser(name)
        if name == "compare":
            cmd.add_argument("models", nargs="+")
            cmd.add_argument("--dataset", required=True)
        else:
            cmd.add_argument("dataset")
            cmd.add_argument("--models", nargs="+")
        cmd.add_argument(
            "--live",
            action="store_true",
            help="Send dataset text to the API. Charges may apply.",
        )
        cmd.add_argument("--repeat", type=int, default=1)
        cmd.add_argument(
            "--images", type=Path, help="Allowed root directory for live photo cases"
        )
        cmd.add_argument("--csv", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "analyze":
            meal = MealAnalyzer(
                args.model, language=args.language, database=args.database
            ).analyze(*args.photos, text=args.text, mode=args.mode)
            if args.format == "text":
                for item in meal.items:
                    print(f"{item.name} {item.grams:g} g ({item.source})")
                print(f"{meal.calories:g} kcal | {meal.usage.total} tokens")
                if not meal.items:
                    print("No food identified")
                if meal.warnings:
                    print("Review:", ", ".join(meal.warnings))
            else:
                print(
                    json.dumps(
                        dict(
                            **asdict(meal),
                            totals=meal.totals(),
                            token_count=meal.usage.total,
                        ),
                        ensure_ascii=False,
                    )
                )
        else:
            if args.csv and args.csv.exists():
                raise FileExistsError
            reports = compare(
                args.dataset,
                args.models,
                live=args.live,
                repeat=args.repeat,
                image_root=args.images,
            )
            if args.csv:
                if args.csv.exists():
                    raise FileExistsError
                with args.csv.open("x", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    keys = [
                        "accuracy",
                        "precision",
                        "recall",
                        "f1",
                        "kcal_at_reference_weight",
                        "grams",
                        "kcal",
                        "p",
                        "f",
                        "c",
                    ]
                    writer.writerow(
                        [
                            "model",
                            "attempts",
                            "failure_rate",
                            "partial_count",
                            "known_tokens",
                            "unknown_usage",
                            "mean_latency_ms",
                            *keys,
                        ]
                    )
                    for r in reports:
                        name = r["model"]
                        if name.lstrip().startswith(("=", "+", "-", "@")):
                            name = "'" + name
                        writer.writerow(
                            [
                                name,
                                r["attempts"],
                                r["failure_rate"],
                                r["partial_count"],
                                r["known_tokens"],
                                r["unknown_usage"],
                                r["mean_latency_ms"],
                                *((r["metrics"] or {}).get(k) for k in keys),
                            ]
                        )
            print(json.dumps(reports, indent=2, allow_nan=False))
            if any(not r["metrics"] for r in reports):
                return 1
    except Exception as exc:
        print(
            f"MealTrace: {type(exc).__name__}. Check input, optional dependencies and credentials.",
            file=sys.stderr,
        )
        return 2
    return 0

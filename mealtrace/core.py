"""Portion arithmetic and comparison of meal estimates."""

import re
from dataclasses import dataclass, replace
from math import fsum, isfinite

__version__ = "0.5.0"

__all__ = ["Food", "Meal", "Usage", "from_items"]


def check(value, upper):
    if (
        type(value) not in (int, float)
        or not 0 <= value <= upper
        or not isfinite(value)
    ):
        raise ValueError(f"Expected a finite number between 0 and {upper}")


@dataclass(frozen=True)
class Food:
    """Nutrients per 100 g, with portion mass in grams."""

    name: str
    grams: float
    kcal: float
    p: float
    f: float
    c: float
    source: str = "estimate"
    identity: str = "unknown"
    weight: str = "unknown"
    grams_low: float | None = None
    grams_high: float | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Missing food name")
        if self.identity not in (
            "unknown",
            "low",
            "medium",
            "high",
        ) or self.weight not in ("unknown", "low", "medium", "high", "provided"):
            raise ValueError("Invalid confidence")
        check(self.grams, 5000)
        if self.grams <= 0:
            raise ValueError("Portion must weigh more than zero grams")
        check(self.kcal, 1000)
        for value in (self.p, self.f, self.c):
            check(value, 100)

        if self.p + self.f + self.c > 101:
            raise ValueError("Macronutrient mass exceeds serving mass")
        if self.grams_low is not None or self.grams_high is not None:
            check(self.grams_low, 5000)
            check(self.grams_high, 5000)
            if not 0 < self.grams_low <= self.grams <= self.grams_high:
                raise ValueError("Invalid portion bounds")

    def portion(self, grams):
        return replace(
            self, grams=grams, grams_low=grams, grams_high=grams, weight="provided"
        )


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0

    def __post_init__(self):
        if (
            any(
                type(n) is not int or n < 0
                for n in (self.input_tokens, self.output_tokens, self.reasoning_tokens)
            )
            or self.reasoning_tokens > self.output_tokens
        ):
            raise ValueError("Invalid token counts")

    @property
    def total(self):
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class Meal:
    items: tuple[Food, ...]
    usage: Usage = Usage()
    issues: tuple[str, ...] = ()

    @property
    def calories(self):
        return self.totals()["kcal"]

    @property
    def protein(self):
        return self.totals()["p"]

    @property
    def warnings(self):
        return self.issues + tuple(
            flag for item in self.items for flag in item.warnings
        )

    @property
    def confidence(self):
        levels = ("unknown", "low", "medium", "high", "provided")
        return {
            key: min(
                (getattr(i, key) for i in self.items),
                key=levels.index,
                default="unknown",
            )
            for key in ("identity", "weight")
        }

    def __post_init__(self):
        object.__setattr__(self, "items", tuple(self.items))
        if not all(isinstance(item, Food) for item in self.items):
            raise TypeError("Expected Food objects")

    def energy_range(self):
        if not self.items or any(i.grams_low is None for i in self.items):
            return None
        return tuple(
            fsum(i.kcal * getattr(i, key) / 100 for i in self.items)
            for key in ("grams_low", "grams_high")
        )

    def totals(self):
        return {
            key: fsum(getattr(i, key) * i.grams / 100 for i in self.items)
            for key in ("kcal", "p", "f", "c")
        }


def same_food(a, b):
    def tokens(x):
        return sorted(re.findall(r"[^\W_]+", x.casefold()))

    return bool(tokens(a)) and tokens(a) == tokens(b)


def _food(row, values, source):
    basis = values.get("basis_g", 100)
    check(basis, 5000)
    if not basis:
        raise ValueError("Missing nutrition basis")
    nutrients = []
    for key in ("kcal", "p", "f", "c"):
        value = values[key]
        check(value, basis * 10)
        nutrients.append(value * 100 / basis)
    return Food(
        row["name"],
        row["grams"],
        *nutrients,
        source=source,
        identity=row.get("identity", "unknown"),
        weight=row.get("weight", "unknown"),
        grams_low=row.get("grams_low"),
        grams_high=row.get("grams_high"),
    )


def from_items(items, lookup=None, usage=Usage(), *, duplicates="flag"):
    """Read legacy per-100 g rows or rows with an explicit nutrient basis."""
    if duplicates not in ("flag", "keep", "error"):
        raise ValueError("Invalid duplicate policy")
    foods = []
    issues = []
    seen = set()
    for index, row in enumerate(items):
        if index >= 10:
            raise ValueError("Too many foods")
        if type(row.get("label", False)) is not bool:
            raise ValueError("Expected boolean label")
        food = _food(row, row, "label" if row.get("label") else "estimate")
        key = (
            tuple(sorted(re.findall(r"[^\W_]+", food.name.casefold()))),
            food.grams,
            food.kcal,
            food.p,
            food.f,
            food.c,
        )
        if key in seen and duplicates != "keep":
            if duplicates == "error":
                raise ValueError("Duplicate item")
            issues.append(f"duplicate:{index + 1}")
            continue
        seen.add(key)
        flags = []
        query = row.get("english")
        if (
            food.source == "estimate"
            and lookup
            and query
            and row.get("kind", "single") == "single"
        ):
            try:
                hit = lookup(query)
                if hit is not None:
                    if "name" in hit and not same_food(query, hit["name"]):
                        raise ValueError("Different food")
                    candidate = _food(row, hit, "database")
                    if abs(candidate.kcal - food.kcal) > max(
                        25, food.kcal * 0.30
                    ) or any(
                        abs(getattr(candidate, k) - getattr(food, k)) > 10
                        for k in ("p", "f", "c")
                    ):
                        raise ValueError("Conflicting nutrition")
                    if inconsistent(candidate):
                        raise ValueError("Inconsistent nutrients")
                    food = candidate
            except Exception:
                flags.append("lookup_unverified")
        if inconsistent(food):
            flags.append("check_energy")
        if row.get("uncertain", False):
            flags.append("recipe_uncertain")
        foods.append(replace(food, warnings=tuple(flags)))
    return Meal(tuple(foods), usage, tuple(issues))


def inconsistent(item):
    approximate = 4 * (item.p + item.c) + 9 * item.f
    return abs(item.kcal - approximate) > max(25, item.kcal * 0.25)

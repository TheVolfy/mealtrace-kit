# MealTrace Kit � 0.5.0

A Python toolkit for checking meal estimates. Keep portion weights separate from nutrients per 100 g, inspect the source of each value, and compare estimated meals with weighed references.

## Compare two saved runs in a minute

From a repository checkout run these commands to reproduce four synthetic examples on Python 3.10+ without credentials.

```bash
python -m pip install .
mealtrace benchmark examples --csv report.csv
mealtrace compare baseline candidate --dataset examples
```

The example intentionally includes a wrong ingredient with the right nutrient totals. The baseline misses one meal entirely and repeats a portion in another. Inspect failure_rate, partial_count and the per-trial metrics together. The example uses fabricated nutrient values, latency and usage to test the software. For historical measurements see the separate pilot below.

## Changes in 0.5.0

- Duplicate rows with the same normalized name, portion and per-100 g nutrients count once. Inspect meal.issues for duplicate, clarify and invalid entries with one-based row numbers. Explicitly pass duplicates="keep" for repeated identical portions or "error" to reject them. Near duplicates require review.
- A partially valid response keeps usable rows. Totals exclude rejected entries. Check meal.warnings before displaying totals. Clarify and ResponseError carry usage when the service returned it.
- Three recognition modes cover complete meals, explicit ingredient lists and package labels. The label mode requires complete nutrition facts and rejects estimates.
- Offline evaluation, optional network adapters, async execution and CLI commands share the same Python core. See [evaluation and data sources](GUIDE.md).

```python
from mealtrace import MealAnalyzer

analyzer = MealAnalyzer(model="gpt-5.4-mini", language="en")
meal = analyzer.analyze(text="150 g cooked rice", mode="ingredients")
print(meal.calories, meal.protein, meal.confidence, meal.warnings)
# Within an async function, use await analyzer.analyze_async("lunch.jpg")
```

This example needs the vision extra and makes a billable request. The async method runs the synchronous client in a worker thread. Cancelling an await does not cancel an in-flight API call.

## Try it offline

Python 3.10 or later. From a checkout run `python -m pip install .`. The core uses the standard library.

```python
from mealtrace import Food, Meal, evaluate

rice = Food("Cooked rice", grams=150, kcal=130, p=3, f=1, c=28)
estimate = Meal([rice])
reference = Meal([rice.portion(100)])
print(estimate.totals())  # 195 kcal, 4.5 g protein, 1.5 g fat, 42 g carbs
print(evaluate([(estimate, reference)]))  # absolute errors, including 50 g and 65 kcal
```

Numbers in this example are illustrative. All nutrient fields on Food are **per 100 g**. Meal totals use the portion mass. The evaluator averages absolute differences across pairs without rounding. Empty estimates count as zero. Empty references raise an error.

## Analyze text or photos

Install with `python -m pip install ".[vision]"` and set OPENAI_API_KEY outside the repository. This example sends data to the configured API and can incur charges.

```python
from pathlib import Path
from openai import OpenAI
from mealtrace.vision import analyze

meal = analyze(OpenAI(max_retries=0), model="gpt-5.4-mini",
               photos=[Path("lunch.jpg").read_bytes()])
for food in meal.items:
    print(food.name, food.grams, food.source)
print(meal.totals(), meal.usage.total)
```

Supply up to three views of one meal, up to 1,500 characters of text, or both. Images are oriented and re-encoded as JPEG within 1280 × 1280. The adapter requests up to ten items. An empty result means no food was identified. Incomplete responses and invalid quantities raise exceptions. Reasoning tokens are already included in output tokens.

Use `from_items(rows, lookup=...)` or pass the same lookup to `analyze`. Each row needs name, grams, kcal, p, f and c. A true label flag preserves supplied values. Otherwise an optional lookup receives the English name from the english field and returns kcal, p, f and c per 100 g or None. Sources are label, database or estimate. Verify label readings and database matches before use.

## Changes in 0.2.0

The meal-2.0 adapter supports language="en" or "ru" for food names. Single foods can use a lookup. Mixed dishes and package results skip it. The optional basis_g field describes the mass behind the nutrient figures, independently of the portion weight. For example, 150 kcal per 50 g becomes 300 kcal per 100 g. Legacy rows default to 100 g. Positive subgram quantities are accepted.

Food.identity and Food.weight are separate qualitative estimates. Uncertain rows appear in Meal.issues. When all rows need review the adapter raises mealtrace.vision.Clarify. Inspect Food.warnings for recipe_uncertain, lookup_unverified and check_energy. A rough 4/9/4 energy comparison flags differences above both 25 kcal and 25% per 100 g. These are review heuristics. Ingredient mass is checked with a one-gram rounding tolerance. A database candidate must have matching name tokens if named, plausible energy and similar nutrients. Exceptions in the optional lookup preserve the original estimate.

Meal.energy_range() returns lower and upper kcal estimates from portion bounds alone, or None without bounds. The bounds have no calibrated probability. A supplied weight fixes both bounds. Review package portions before recording them.

## One plate, 18 estimates

Run `python examples/pilot.py` to reproduce the summary from the included CSV without a key. The original Fit Bot experiment used one [CC0 photograph of spaghetti alla carbonara](https://commons.wikimedia.org/wiki/File:Kesselbach,_Spaghetti_alla_carbonara.jpg) resized to 1280 × 960. Each model version received one request. The original adapter used Russian instructions. Version 0.2.0 uses a revised schema and instructions. The CSV describes historical runs only.

| Measure | Observed |
| --- | ---: |
| Estimated weight | 252.5–420 g |
| Median estimated weight | 350 g |
| Total tokens per request | 381–26,000 |
| Total across 18 runs | 54,979 |

The plate was never weighed for this experiment. These observations measure variation only. They cannot establish accuracy or typical cost. The next evaluation needs measured portions, documented nutrition references and repeated runs.

## Privacy and limitations

Only submit content you have permission to share. The optional adapter sets store=False. Provider retention and organization sharing settings still apply. The library does not enforce spending limits. A photo cannot reliably reveal oil, hidden ingredients or portion mass. Use estimates for review only. Do not rely on them for medical decisions.

## Contributing

Install the vision extra and run `python -m unittest discover -s tests`. Tests use a mock client and require no credentials. Include a small regression test with changes. Use synthetic fixtures or openly licensed data with attribution. Keep private meal logs, keys and raw API responses out of contributions.

MIT license.

# Evaluation and data sources

## Dataset

Start from [examples/cases.jsonl](examples/cases.jsonl). Each UTF-8 line represents an independent case. Give it a unique id and a nonempty reference array. Each food needs a name, measured edible grams and kcal, p, f and c per 100 g. Keep the same language and naming conventions across references and predictions. Document the scale, recipe, preparation and nutrient source for real observations. Never include a measured portion in a blind model input.

For offline comparisons provide predictions keyed by model. Each value holds an items list, optional latency_ms and optional usage with input_tokens, output_tokens and reasoning_tokens. Reasoning is a subset of output. Missing estimates count as failed trials. A report contains known token totals and the number of trials with missing usage. CSV files are created only at new paths. JSON on standard output includes individual trials.

## Live evaluation

Install the vision extra. Supply text or a photos array containing up to three relative filenames. Set mode to meal, ingredients or label. The live runner reads images only from the explicitly chosen directory. Review every case before running. Only use images you can legally send to the provider.

```bash
mealtrace analyze lunch.jpg --format json
mealtrace analyze package.jpg --mode label
mealtrace compare gpt-5.4-mini gpt-5.1 --dataset cases.jsonl --live --images ./photos --repeat 3 --csv summary.csv
```

These commands make billable requests. Attempts equal cases × repetitions × models. The runner does not apply Fit Bot quotas. The default client disables retries. For reproducibility record the release, exact model versions and image hashes alongside the report.

## Reading the report

- Grams, kcal, protein, fat and carbs are mean absolute errors per nonempty prediction. WAPE is the sum of absolute errors divided by the summed reference, expressed as a fraction. Zero denominators yield null.
- kcal_at_reference_weight rescales total estimated energy by reference mass divided by predicted mass and reports mean absolute error. It holds the estimated ingredient proportions fixed.
- Accuracy requires identical multisets of food names after case folding, word sorting and punctuation removal. Precision, recall and F1 use pooled matched item counts. Synonyms and translations need an external naming policy.
- Empty responses and exceptions increase failure_rate. Partial responses count in metrics and partial_count. Compare coverage alongside quality. The lower-level evaluate function accepts empty estimates as zero when passed explicitly.
- Latency is the mean over trials with recorded times. Missing values are excluded. Failure details contain exception types only.

## Optional database calls

The default is offline nutrient reconciliation. Setting database on MealAnalyzer sends English food names to the selected service for single items. Complete labels and mixed dishes skip the lookup. A failed or conflicting lookup retains the estimate with a warning. A missing match leaves the source as estimate. No credentials ship with the library.

| Name | Setup | Coverage |
| --- | --- | --- |
| usda | USDA_API_KEY | [FoodData Central](https://fdc.nal.usda.gov/api-guide/) SR Legacy |
| fatsecret | FATSECRET_CLIENT_ID and FATSECRET_CLIENT_SECRET | [FatSecret](https://platform.fatsecret.com/docs/v3/food.get) gram-based servings subject to account access |
| openfoodfacts | OFF_USER_AGENT identifying the application and contact | [Open Food Facts](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/) matching packaged foods |

For a known barcode call OpenFoodFacts().barcode("…") from mealtrace.databases with an 8, 12, 13 or 14 digit string. Check the product and units before use. Volume-based labels require independent density information. Respect provider rate limits, licensing and attribution, including Open Food Facts ODbL requirements. The MIT license covers the software only.

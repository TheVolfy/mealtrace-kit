"""Small opt-in HTTP clients. Only exact name matches are used."""

import base64
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .core import from_items, same_food


def fetch(url, params=None, headers=None, data=None):
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers=headers or {}, data=data)
    with urlopen(req, timeout=12) as res:
        return json.load(res)


def nutrients(name, data, keys, basis=100):
    try:
        row = dict(
            name=name,
            basis_g=float(basis),
            **{
                dest: float(data[k])
                for dest, k in zip(("kcal", "p", "f", "c"), keys, strict=True)
            },
        )
        from_items([dict(row, grams=100)])
        return row
    except (ValueError, TypeError, KeyError):
        return None


class USDA:
    def __init__(self, key=None):
        self.key = key or os.environ["USDA_API_KEY"]

    def __call__(self, name):
        result = fetch(
            "https://api.nal.usda.gov/fdc/v1/foods/search",
            {"query": name, "pageSize": 12, "dataType": "SR Legacy"},
            {"X-Api-Key": self.key},
        )
        for item in result.get("foods", []):
            if same_food(name, item["description"]):
                fields = {
                    x["nutrientId"]: x.get("value") for x in item["foodNutrients"]
                }
                hit = nutrients(item["description"], fields, (1008, 1003, 1004, 1005))
                if hit:
                    return hit


class OpenFoodFacts:
    def __init__(self, user_agent=None):
        self.headers = {"User-Agent": user_agent or os.environ["OFF_USER_AGENT"]}

    def barcode(self, code):
        if not code.isascii() or not code.isdigit() or len(code) not in (8, 12, 13, 14):
            raise ValueError("Invalid barcode")
        result = fetch(
            f"https://world.openfoodfacts.org/api/v2/product/{code}.json",
            {"fields": "product_name,nutriments,nutrition_data_per"},
            self.headers,
        )
        return self._product(result.get("product", {}))

    @staticmethod
    def _product(product):
        if (
            not product.get("product_name")
            or "ml" in str(product.get("nutrition_data_per", "")).lower()
        ):
            return None
        return nutrients(
            product["product_name"],
            product.get("nutriments", {}),
            ("energy-kcal_100g", "proteins_100g", "fat_100g", "carbohydrates_100g"),
        )

    def __call__(self, name):
        data = fetch(
            "https://world.openfoodfacts.org/cgi/search.pl",
            {
                "search_terms": name,
                "search_simple": 1,
                "action": "process",
                "json": 1,
                "page_size": 10,
            },
            self.headers,
        )
        for product in data.get("products", []):
            if same_food(name, product.get("product_name") or ""):
                hit = self._product(product)
                if hit:
                    return hit


class FatSecret:
    def __init__(self, client_id=None, secret=None):
        self.client_id = client_id or os.environ["FATSECRET_CLIENT_ID"]
        self.secret = secret or os.environ["FATSECRET_CLIENT_SECRET"]

    def __call__(self, name):
        auth = base64.b64encode(f"{self.client_id}:{self.secret}".encode()).decode()
        token = fetch(
            "https://oauth.fatsecret.com/connect/token",
            headers={"Authorization": "Basic " + auth},
            data=b"grant_type=client_credentials&scope=basic",
        )["access_token"]

        def call(method, **params):
            return fetch(
                "https://platform.fatsecret.com/rest/server.api",
                dict(method=method, format="json", **params),
                {"Authorization": "Bearer " + token},
            )

        hits = (
            call("foods.search", search_expression=name, max_results=12)
            .get("foods", {})
            .get("food", [])
        )
        for hit in [hits] if isinstance(hits, dict) else hits:
            if not same_food(name, hit["food_name"]):
                continue
            food = call("food.get.v3", food_id=hit["food_id"])["food"]
            if not same_food(name, food["food_name"]):
                continue
            servings = food["servings"]["serving"]
            for row in [servings] if isinstance(servings, dict) else servings:
                if row.get("metric_serving_unit") == "g":
                    value = nutrients(
                        food["food_name"],
                        row,
                        ("calories", "protein", "fat", "carbohydrate"),
                        row.get("metric_serving_amount"),
                    )
                    if value:
                        return value


def database(name):
    if not isinstance(name, str):
        return name
    return {"usda": USDA, "fatsecret": FatSecret, "openfoodfacts": OpenFoodFacts}[
        name
    ]()

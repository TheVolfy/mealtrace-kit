import unittest
from unittest.mock import patch

from mealtrace.databases import USDA, FatSecret, OpenFoodFacts


@patch("mealtrace.databases.fetch")
class Sources(unittest.TestCase):
    def test_usda(self, fetch):
        fetch.return_value = {
            "foods": [
                {
                    "description": "Rice, cooked",
                    "foodNutrients": [
                        {"nutrientId": i, "value": n}
                        for i, n in zip([1008, 1003, 1004, 1005], [130, 3, 1, 28])
                    ],
                }
            ]
        }
        self.assertEqual(USDA("dummy")("cooked rice")["kcal"], 130)
        self.assertIsNone(USDA("dummy")("uncooked rice"))

    def test_fatsecret(self, fetch):
        fetch.side_effect = [
            {"access_token": "fake"},
            {"foods": {"food": {"food_name": "rice", "food_id": "1"}}},
            {
                "food": {
                    "food_name": "rice",
                    "servings": {
                        "serving": {
                            "metric_serving_unit": "g",
                            "metric_serving_amount": "50",
                            "calories": "65",
                            "fat": "0.5",
                            "protein": "1.5",
                            "carbohydrate": "14",
                        }
                    },
                }
            },
        ]
        self.assertEqual(FatSecret("id", "secret")("rice")["basis_g"], 50)

    def test_barcode(self, fetch):
        p = {
            "product_name": "rice",
            "nutriments": {
                "energy-kcal_100g": 130,
                "proteins_100g": 3,
                "fat_100g": 1,
                "carbohydrates_100g": 28,
            },
        }
        fetch.return_value = {"product": p}
        off = OpenFoodFacts("Test")
        self.assertEqual(off.barcode("12345678")["kcal"], 130)
        with self.assertRaises(ValueError):
            off.barcode("x")
        del p["nutriments"]["fat_100g"]
        self.assertIsNone(off.barcode("12345678"))

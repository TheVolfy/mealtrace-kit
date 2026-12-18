import unittest
from mealtrace import Food, Meal, Usage, from_items, evaluate


class Core(unittest.TestCase):
    def setUp(self):
        self.row = dict(
            name="Rice", english="rice", grams=150, kcal=130, p=3, f=1, c=28
        )
        self.food = Food("Rice", 150, 130, 3, 1, 28)

    def test_scale(self):
        meal = Meal([self.food, self.food.portion(50)])
        self.assertEqual(meal.totals(), dict(kcal=260, p=6, f=2, c=56))

    def test_invalid(self):
        for x in [True, 0, -1, 5001, float("inf"), float("nan"), "100"]:
            with self.subTest(x=x), self.assertRaises(ValueError):
                self.food.portion(x)

    def test_label(self):
        m = from_items([dict(self.row, label=True)], lambda _: self.fail())
        self.assertEqual(m.items[0].source, "label")

    def test_database(self):
        m = from_items([self.row], lambda _: dict(self.row, kcal=100, c=20))
        self.assertEqual(m.totals()["kcal"], 150)
        self.assertEqual(m.items[0].source, "database")

    def test_database_energy_mismatch(self):
        meal = from_items([self.row], lambda _: dict(self.row, kcal=100))
        self.assertEqual(meal.totals()["kcal"], 195)
        self.assertIn("lookup_unverified", meal.items[0].warnings)

    def test_miss(self):
        self.assertEqual(from_items([self.row], lambda _: None).items[0], self.food)

    def test_errors(self):
        result = evaluate([(Meal([self.food]), Meal([self.food.portion(100)]))])
        self.assertEqual(result["grams"], 50)
        self.assertEqual(result["kcal"], 65)

    def test_empty(self):
        with self.assertRaises(ValueError):
            evaluate([])
        self.assertEqual(evaluate([(Meal([]), Meal([self.food]))])["grams"], 150)

    def test_usage(self):
        self.assertEqual(Usage(310, 71, 20).total, 381)
        with self.assertRaises(ValueError):
            Usage(0, 1, 2)

    def test_limits(self):
        with self.assertRaises(ValueError):
            from_items([self.row] * 11)

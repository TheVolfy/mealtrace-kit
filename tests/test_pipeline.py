import unittest
from types import SimpleNamespace
import json
from mealtrace import from_items, same_food
from mealtrace.vision import parse, Clarify

ROW = dict(
    name="Rice",
    english="cooked rice",
    label=False,
    kind="single",
    uncertain=False,
    identity="high",
    weight="medium",
    grams=200,
    grams_low=150,
    grams_high=250,
    basis_g=100,
    kcal=130,
    p=3,
    f=1,
    c=28,
)


def sample(**changes):
    return SimpleNamespace(
        status="completed",
        output_text=json.dumps({"items": [dict(ROW, **changes)]}),
        usage=SimpleNamespace(input_tokens=1, output_tokens=2),
    )


class Pipeline(unittest.TestCase):
    def test_subgram(self):
        self.assertAlmostEqual(
            parse(sample(grams=0.5, grams_low=0.25, grams_high=0.8)).totals()["kcal"],
            0.65,
        )

    def test_portion_label(self):
        meal = parse(
            sample(label=True, kind="package", basis_g=50), lambda _: self.fail()
        )
        self.assertEqual(meal.totals()["kcal"], 520)
        self.assertEqual(meal.energy_range(), (390, 650))

    def test_matching(self):
        self.assertFalse(same_food("uncooked rice", "cooked rice"))
        self.assertTrue(same_food("Rice, cooked", "cooked rice"))
        meal = parse(sample(), lambda _: dict(ROW, name="uncooked rice"))
        self.assertIn("lookup_unverified", meal.items[0].warnings)

    def test_conflict(self):
        for hit in [
            dict(ROW, name="cooked rice", kcal=360),
            dict(kcal=130),
            dict(ROW, name="cooked rice", p=40),
        ]:
            meal = parse(sample(), lambda _: hit)
            self.assertEqual(meal.totals()["kcal"], 260)
            self.assertIn("lookup_unverified", meal.items[0].warnings)

    def test_dish(self):
        self.assertEqual(
            parse(sample(kind="dish"), lambda _: self.fail()).items[0].source,
            "estimate",
        )

    def test_timeout(self):
        def unavailable(_):
            raise TimeoutError

        self.assertEqual(parse(sample(), unavailable).items[0].source, "estimate")

    def test_inconsistent(self):
        self.assertIn("check_energy", parse(sample(kcal=500)).items[0].warnings)

    def test_ambiguous(self):
        with self.assertRaises(Clarify):
            parse(sample(identity="low"))

    def test_invalid(self):
        for bad in [
            dict(grams_low=210),
            dict(grams=True),
            dict(kcal=float("nan")),
            dict(p=80),
            dict(basis_g=0),
            dict(weight="made up"),
        ]:
            with self.assertRaises(ValueError):
                parse(sample(**bad))

    def test_old_rows(self):
        meal = from_items([dict(name="Pepper", grams=0.5, kcal=280, p=10, f=2, c=70)])
        self.assertAlmostEqual(meal.totals()["kcal"], 1.4)

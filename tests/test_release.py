import asyncio
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from test_pipeline import ROW, sample

from mealtrace import MealAnalyzer, Usage, evaluate, from_items
from mealtrace.benchmark import compare
from mealtrace.cli import main
from mealtrace.vision import Clarify, ResponseError, parse

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class Recovery(unittest.TestCase):
    def test_partial(self):
        r = sample()
        r.output_text = json.dumps(
            {"items": [dict(ROW, identity="low"), ROW, dict(ROW, grams=-1), ROW]}
        )
        meal = parse(r)
        self.assertEqual(meal.calories, 260)
        self.assertEqual(meal.usage.total, 3)
        self.assertEqual(meal.issues, ("clarify:1", "invalid:3", "duplicate:4"))

    def test_unresolved(self):
        with self.assertRaises(Clarify) as ctx:
            parse(sample(identity="low"))
        self.assertEqual(ctx.exception.usage.total, 3)

    def test_broken_json(self):
        r = sample()
        r.output_text = "{"
        with self.assertRaises(ResponseError) as ctx:
            parse(r)
        self.assertEqual(ctx.exception.usage.total, 3)

    def test_incomplete(self):
        r = sample()
        r.status = "incomplete"
        with self.assertRaises(ResponseError) as ctx:
            parse(r)
        self.assertEqual(ctx.exception.usage.total, 3)

    def test_policy(self):
        self.assertEqual(from_items([ROW, ROW]).calories, 260)
        self.assertEqual(from_items([ROW, ROW], duplicates="keep").calories, 520)
        with self.assertRaises(ValueError):
            from_items([ROW, ROW], duplicates="error")
        self.assertEqual(len(from_items([ROW, dict(ROW, grams=220)]).items), 2)

    def test_ingredient_mode(self):
        client = Mock()
        client.responses.create.return_value = sample()
        meal = asyncio.run(
            MealAnalyzer(client=client).analyze_async(text="rice", mode="ingredients")
        )
        self.assertEqual(meal.protein, 6)
        self.assertIn(
            "ingredient list", client.responses.create.call_args.kwargs["instructions"]
        )

    def test_label_only(self):
        with self.assertRaises(Clarify):
            parse(sample(), mode="label")


class Metrics(unittest.TestCase):
    def test_adjusted_weight(self):
        result = evaluate([(from_items([ROW]), from_items([dict(ROW, grams=250)]))])
        self.assertEqual(result["kcal"], 65)
        self.assertEqual(result["kcal_at_reference_weight"], 0)

    def test_identity(self):
        m = evaluate([(from_items([ROW]), from_items([dict(ROW, name="different")]))])
        self.assertEqual((m["kcal"], m["accuracy"], m["f1"]), (0, 0, 0))

    def test_zero(self):
        meal = from_items([dict(ROW, f=0)])
        self.assertIsNone(evaluate([(meal, meal)])["wape"]["f"])

    def test_same_name(self):
        meal = from_items([ROW])
        self.assertEqual(evaluate([(meal, meal)])["f1"], 1)

    def test_saved(self):
        a, b = compare(EXAMPLES)
        self.assertEqual(a["failure_rate"], 0.25)
        self.assertEqual(a["partial_count"], 1)
        self.assertEqual(a["known_tokens"], 640)
        self.assertAlmostEqual(b["metrics"]["recall"], 0.8)

    def test_offline_cli(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            redirect_stdout(io.StringIO()) as out,
        ):
            dest = Path(tmp) / "report.csv"
            self.assertEqual(
                main(
                    [
                        "compare",
                        "candidate",
                        "baseline",
                        "--dataset",
                        str(EXAMPLES),
                        "--csv",
                        str(dest),
                    ]
                ),
                0,
            )
            self.assertEqual(json.loads(out.getvalue())[0]["model"], "candidate")
            self.assertEqual(len(dest.read_text().splitlines()), 3)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(
                    main(["benchmark", str(EXAMPLES), "--csv", str(dest)]), 2
                )

    def test_live_failure(self):
        with patch("mealtrace.benchmark.MealAnalyzer") as cls:
            cls.return_value.analyze.side_effect = Clarify("unclear", Usage(100, 50))
            result = compare(EXAMPLES, ["demo"], live=True, repeat=2)[0]
            self.assertEqual(
                (result["failure_rate"], result["known_tokens"]), (1, 1200)
            )

    def test_photo_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "images").mkdir()
            (d / "outside.jpg").write_bytes(b"")
            (d / "cases.jsonl").write_text(
                json.dumps(dict(id=1, reference=[ROW], photos=["../outside.jpg"]))
            )
            with self.assertRaises(ValueError):
                compare(d, ["demo"], live=True, image_root=d / "images")

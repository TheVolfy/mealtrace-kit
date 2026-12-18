import unittest
import io
import base64
from unittest.mock import Mock
from PIL import Image
from mealtrace.vision import analyze


class Vision(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.r = self.client.responses.create.return_value
        self.r.status = "completed"
        self.r.output_text = '{"items":[]}'
        self.r.usage.input_tokens = 40
        self.r.usage.output_tokens = 20
        self.r.usage.output_tokens_details.reasoning_tokens = 10

    def test_photos(self):
        buf = io.BytesIO()
        Image.new("RGB", (1600, 1200)).save(buf, "PNG")
        meal = analyze(self.client, model="test", photos=[buf.getvalue()] * 3)
        self.assertEqual(meal.usage.total, 60)
        params = self.client.responses.create.call_args.kwargs
        self.assertFalse(params["store"])
        content = params["input"][0]["content"]
        self.assertEqual(len(content), 4)
        with Image.open(
            io.BytesIO(base64.b64decode(content[1]["image_url"].split(",")[1]))
        ) as im:
            self.assertEqual(im.size, (1280, 960))

    def test_input(self):
        for args in [{}, {"photos": [b""] * 4}, {"text": "x" * 1501}]:
            with self.assertRaises(ValueError):
                analyze(self.client, model="test", **args)
        self.client.responses.create.assert_not_called()

    def test_incomplete(self):
        self.r.status = "incomplete"
        with self.assertRaises(ValueError):
            analyze(self.client, model="test", text="rice")

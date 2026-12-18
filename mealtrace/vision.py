"""Meal recognition with explicit nutrient basis and portion bounds."""

import base64
import io
import json

from PIL import Image, ImageOps

from . import Usage, from_items
from .prompts import VERSION as VERSION
from .prompts import instructions

LEVELS = ["low", "medium", "high"]
FIELDS = {
    k: {"type": "number"}
    for k in ("grams", "grams_low", "grams_high", "basis_g", "kcal", "p", "f", "c")
}
FIELDS.update(
    name={"type": "string"},
    english={"type": "string"},
    label={"type": "boolean"},
    uncertain={"type": "boolean"},
    kind={"type": "string", "enum": ["single", "dish", "package"]},
    identity={"type": "string", "enum": LEVELS},
    weight={"type": "string", "enum": LEVELS + ["provided"]},
)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "maxItems": 10,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": FIELDS,
                "required": list(FIELDS),
            },
        }
    },
}


class ResponseError(ValueError):
    def __init__(self, message, usage=Usage()):
        super().__init__(message)
        self.usage = usage


class Clarify(ResponseError):
    """The meal requires more information."""


def prepare(text, photos):
    if len(photos) > 3 or len(text) > 1500 or not (text.strip() or photos):
        raise ValueError("Supply up to 3 photos or 1500 characters of text")
    content = [dict(type="input_text", text=text.strip() or "Identify the foods")]
    for raw in photos:
        if len(raw) > 12_000_000:
            raise ValueError("Image too large")
        with Image.open(io.BytesIO(raw)) as im:
            if im.width * im.height > 24_000_000 or im.format not in (
                "JPEG",
                "PNG",
                "WEBP",
            ):
                raise ValueError("Unsupported image")
            im.thumbnail((1280, 1280))
            out = io.BytesIO()
            ImageOps.exif_transpose(im).convert("RGB").save(out, "JPEG", quality=85)
            url = "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
            content.append(dict(type="input_image", image_url=url))
    return content


def _validate(row):
    if not isinstance(row, dict) or row.keys() != FIELDS.keys():
        raise ValueError("Invalid fields")
    for key, spec in FIELDS.items():
        value = row[key]
        if (
            type(value)
            not in {"number": (int, float), "string": (str,), "boolean": (bool,)}[
                spec["type"]
            ]
        ):
            raise ValueError("Invalid field type")
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError("Invalid category")
        if isinstance(value, str) and (
            len(value) > 96 or not value.strip() or not value.isprintable()
        ):
            raise ValueError("Invalid name")
    if row["identity"] == "low":
        raise Clarify("Provide food name or preparation")
    if (
        row["weight"] == "provided"
        and not row["grams_low"] == row["grams"] == row["grams_high"]
    ):
        raise Clarify("Conflicting weight")
    if not row["label"] and row["basis_g"] != 100:
        raise Clarify("Check serving size")


def parse(response, lookup=None, *, mode="meal"):
    u = getattr(response, "usage", None)
    usage = (
        Usage(
            u.input_tokens,
            u.output_tokens,
            getattr(getattr(u, "output_tokens_details", None), "reasoning_tokens", 0)
            or 0,
        )
        if u
        else Usage()
    )
    if response.status != "completed" or not response.output_text:
        raise ResponseError("No complete estimate returned", usage)
    try:
        rows = json.loads(response.output_text)["items"]
    except (ValueError, TypeError, KeyError) as exc:
        raise ResponseError("Invalid meal response", usage) from exc
    if not isinstance(rows, list) or len(rows) > 10:
        raise ResponseError("Invalid food list", usage)
    accepted = []
    indices = []
    issues = []
    for index, row in enumerate(rows, 1):
        try:
            _validate(row)
            if mode == "label" and (not row["label"] or row["kind"] != "package"):
                raise Clarify("Incomplete label")
            from_items([row])
        except Clarify:
            issues.append(f"clarify:{index}")
        except (ValueError, TypeError, KeyError, OverflowError):
            issues.append(f"invalid:{index}")
        else:
            accepted.append(row)
            indices.append(index)
    if issues and not accepted:
        raise Clarify(", ".join(issues), usage)
    meal = from_items(accepted, lookup, usage)
    for issue in meal.issues:
        key, num = issue.split(":")
        issues.append(f"{key}:{indices[int(num) - 1]}")
    return type(meal)(meal.items, usage, tuple(issues))


def analyze(
    client,
    *,
    model=None,
    text="",
    photos=(),
    lookup=None,
    language="en",
    transport=None,
    mode="meal",
):
    if language not in ("ru", "en"):
        raise ValueError("Choose ru or en")
    content = prepare(text, photos)
    params = dict(
        store=False,
        instructions=instructions(mode, language),
        text={
            "format": dict(
                type="json_schema", name="MealV2", schema=SCHEMA, strict=True
            )
        },
    )
    if transport is not None:
        response = transport(client, content, **params)
    else:
        if not model:
            raise ValueError("Supply model or transport")
        response = client.responses.create(
            model=model,
            max_output_tokens=2048,
            input=[dict(role="user", content=content)],
            **params,
        )
    return parse(response, lookup, mode=mode)

"""Convenience API. Network dependencies are loaded on demand."""

import asyncio
from pathlib import Path

from .databases import database as resolve


class MealAnalyzer:
    def __init__(
        self,
        model="gpt-5.4-mini",
        *,
        database=None,
        language="en",
        client=None,
        transport=None,
    ):
        self.model = model
        self.lookup = resolve(database)
        self.language = language
        self.client = client
        self.transport = transport

    def analyze(self, *photos, text="", mode="meal"):
        from .vision import analyze

        if len(photos) > 3:
            raise ValueError("At most three photos")
        if self.client is None:
            from openai import OpenAI

            self.client = OpenAI(max_retries=0, timeout=45)
        images = []
        for photo in photos:
            if isinstance(photo, bytes):
                images.append(photo)
            else:
                with Path(photo).open("rb") as f:
                    images.append(f.read(12_000_001))
        return analyze(
            self.client,
            model=self.model,
            lookup=self.lookup,
            language=self.language,
            transport=self.transport,
            text=text,
            photos=images,
            mode=mode,
        )

    async def analyze_async(self, *photos, **kwargs):
        return await asyncio.to_thread(self.analyze, *photos, **kwargs)

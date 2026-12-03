"""Backtest: why should anyone trust the forecast?

Run the whole analysis as of a past date: every Keenable search uses query_time, so no
page newer than that date can leak in. Then search what was published after it, and let
Claude grade the old forecast against what actually happened."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from .evidence import Ledger
from .keenable import Keenable, KeenableError
from .llm import Claude


class Call(BaseModel):
    recommendation: int = Field(description="0-based index of the recommendation")
    verdict: Literal["paid_off", "mixed", "would_have_hurt", "unknown"]
    why: str = Field(description="One sentence citing evidence ids from after the date")


class Hindsight(BaseModel):
    closest_scenario: Literal["high_high", "high_low", "low_high", "low_low", "none"]
    what_happened: str = Field(description="Three sentences on what the market actually did after the date")
    calls: list[Call]
    score: str = Field(description="One honest line: how good the forecast was")


async def what_happened(kn: Keenable, claude: Claude, competitors: list[dict[str, Any]], ledger: Ledger,
                        as_of: str, analysis: dict[str, Any], sem: asyncio.Semaphore) -> Hindsight | None:
    async def one(comp: dict[str, Any]) -> None:
        async with sem:
            try:
                results = await kn.search(f"{comp['name']} news: launches, pricing, funding, layoffs",
                                          max_results=8, published_after=as_of, snippet_max_length=600)
            except KeenableError:
                return
        for r in results:
            ledger.add(url=r["url"], title=r["title"], snippet=r["snippet"], published_at=r["published_at"],
                       company=comp["name"], topic="after", source="search")

    await asyncio.gather(*(one(c) for c in competitors))
    after = [e for e in ledger.items.values() if e.topic == "after"]
    if not after:
        return None
    forecast = {k: analysis.get(k) for k in ("axis_x", "axis_y", "scenarios", "recommendations")}
    return await claude.parse(Hindsight, (
        "You grade a market forecast made on a past date against what was published afterwards. "
        "Be strict and fair: use only the later sources, cite their ids, and say 'unknown' when "
        "they don't settle a call."), (
        f"The forecast was made on {as_of}.\n<forecast>\n{json.dumps(forecast, ensure_ascii=False)}\n</forecast>\n\n"
        "<published_after>\n" + "\n\n".join(e.brief(500) for e in after) + "\n</published_after>"),
        effort="medium", max_tokens=6000)

"""One way to ask Claude for structured output, shared by every step.

Structured outputs (`messages.parse` with a Pydantic model) mean the pipeline gets typed
objects, never free text to regex. A failed or refused call returns None and the step
says so on the progress panel; the run goes on with what it has."""

from __future__ import annotations

import logging
from collections import Counter
from typing import TypeVar

from pydantic import BaseModel

log = logging.getLogger("claus.llm")
T = TypeVar("T", bound=BaseModel)


class Claude:
    def __init__(self, client, model: str) -> None:
        self.client = client
        self.model = model
        self.usage: Counter[str] = Counter()

    async def parse(self, schema: type[T], system: str, user: str, *, effort: str = "low",
                    max_tokens: int = 8000, fallback: bool = False) -> T | None:
        """fallback=True turns on server-side refusal fallbacks (used for the analysis call)."""
        self.usage["calls"] += 1
        kwargs = dict(model=self.model, max_tokens=max_tokens, output_config={"effort": effort},
                      output_format=schema, system=system, messages=[{"role": "user", "content": user}])
        try:
            if fallback:
                response = await self.client.beta.messages.parse(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
            else:
                response = await self.client.messages.parse(**kwargs)
        except Exception as exc:  # noqa: BLE001 - one failed step never stops the run
            log.warning("Claude call for %s failed: %s", schema.__name__, exc)
            self.usage["failed"] += 1
            return None
        if response.stop_reason == "refusal" or response.parsed_output is None:
            self.usage["failed"] += 1
            return None
        return response.parsed_output


def make_claude(settings) -> Claude | None:
    if not settings.claude_live:
        return None
    try:
        from anthropic import AsyncAnthropic
        return Claude(AsyncAnthropic(), settings.claude_model)
    except Exception:  # noqa: BLE001
        return None

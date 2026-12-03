"""From moves to a decision, the Unicorn Oracle way: drivers (PESTEL plus competition),
a 2x2 scenario matrix from the two most uncertain high-impact drivers, and three ranked
recommendations, each citing the precedents (moves) behind it."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from .llm import Claude


class Driver(BaseModel):
    name: str = Field(description="The force, in under 8 words")
    area: Literal["political", "economic", "social", "technological", "legal", "environmental", "competitive"]
    impact: int = Field(ge=1, le=5, description="How much it moves this founder's results")
    uncertainty: int = Field(ge=1, le=5, description="How unsure we are which way it goes")
    why: str = Field(description="One sentence, citing move ids (M3) or evidence ids (E12)")
    cites: list[str]


class Scenario(BaseModel):
    quadrant: Literal["high_high", "high_low", "low_high", "low_low"] = Field(
        description="First word: axis_x level, second: axis_y level")
    name: str = Field(description="A memorable name, 2 to 4 words")
    story: str = Field(description="What the market looks like in 12 months, two sentences")
    probability: float = Field(ge=0, le=1)
    what_to_do: str = Field(description="The founder's best move in this world, one sentence")
    signposts: list[str] = Field(description="Two or three early signs this world is arriving")


class Recommendation(BaseModel):
    title: str = Field(description="An imperative, under 10 words")
    why: str = Field(description="Two or three sentences citing move ids as precedents")
    precedents: list[str] = Field(description="Move ids this rests on")
    expected_effect: str = Field(description="What it should change and roughly how much, honestly hedged")
    confidence: float = Field(ge=0, le=1)
    risks: list[str]
    action: Literal["discount", "annual_plan", "new_tier", "watch", "none"] = Field(
        description="The CREEM action that starts it: a discount code, an annual plan or a new tier in the "
                    "founder's store; 'watch' to keep monitoring; 'none' for work outside the store")
    discount_percent: int | None = None
    monthly_price: float | None = None


class Analysis(BaseModel):
    claus_says: str = Field(description="One warm, plain sentence from Claus, the founder's assistant: the headline")
    market_summary: str = Field(description="Three sentences on what the market did over the period")
    drivers: list[Driver]
    axis_x: str = Field(description="The first scenario axis: a driver, phrased so it can go high or low")
    axis_y: str = Field(description="The second scenario axis")
    scenarios: list[Scenario] = Field(description="Exactly four, one per quadrant")
    recommendations: list[Recommendation] = Field(description="Three, best first")


SYSTEM = (
    "You are a strategy analyst for a startup founder. You reason only from the evidence given: "
    "competitors' moves with what happened after each, a playbook of how often each kind of move "
    "worked, the founder's own profile, and their CREEM store if connected: their plans (`sales.plans`, "
    "more exact than prices read from their site) and sales. Compare their plans with competitors' "
    "prices when you recommend a discount, plan or tier. Cite move ids (M1) and "
    "evidence ids (E1). Never invent a company, number, date or outcome. When the evidence is "
    "thin, say so, lower the confidence and prefer small reversible moves. Scenario probabilities "
    "must sum to 1."
)


async def analyse(claude: Claude, *, profile: dict[str, Any], competitors: list[dict[str, Any]],
                  moves: list[dict[str, Any]], playbook: list[dict[str, Any]], sales: dict[str, Any],
                  question: str, as_of: str | None) -> Analysis | None:
    slim = [{k: m[k] for k in ("id", "company", "kind", "date", "title", "detail", "outcome", "outcome_note",
                               "evidence", "check", "revenue_effect_pct") if k in m} for m in moves]
    payload = json.dumps({"founder": profile, "competitors": competitors, "moves": slim, "playbook": playbook,
                          "sales": sales}, ensure_ascii=False)
    when = (f"Pretend today is {as_of}: you know nothing after it. " if as_of else "")
    parsed = await claude.parse(Analysis, SYSTEM, (
        f"{when}The founder asks: {question or 'What should I do next?'}\n\n"
        "Find the drivers, pick the two most uncertain high-impact ones as the scenario axes, write "
        "the four scenarios, then recommend three moves. Where a move can start in the founder's CREEM "
        "store, set the action.\n\n"
        f"<evidence>\n{payload}\n</evidence>"), effort="high", max_tokens=16000, fallback=True)
    if parsed is None:
        return None
    total = sum(s.probability for s in parsed.scenarios) or 1
    for s in parsed.scenarios:
        s.probability = round(s.probability / total, 2)
    return parsed

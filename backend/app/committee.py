"""The pricing committee decides what goes in the gift box.

With Claude: three voices (CFO, Growth, Skeptic) argue from the precedents, and Claus
writes the decision. Without Claude: a transparent rule picks the best-held move."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field


class Voice(BaseModel):
    role: Literal["cfo", "growth", "skeptic"]
    says: str = Field(description="One or two sentences, citing precedent ids like P3")


class Gift(BaseModel):
    kind: Literal["discount", "annual_plan", "new_tier", "hold"]
    title: str = Field(description="Short gift name, e.g. 'Switch-over discount for Recapo users'")
    claus_says: str = Field(description="One warm sentence in Little Claus's voice")
    rationale: str = Field(description="Why, in two or three sentences, citing precedent ids")
    precedents: list[str]
    discount_percent: int | None = None
    monthly_price: float | None = None
    confidence: float = Field(ge=0, le=1)
    risks: list[str]


class Committee(BaseModel):
    voices: list[Voice]
    gift: Gift


SYSTEM = (
    "You are the pricing committee of a small software company. You only reason from the "
    "precedents you are given: competitors' real pricing changes, whether each one survived "
    "(nice) or was rolled back (naughty), the live-page audit, and the company's own revenue "
    "around each change. Cite precedent ids. Never invent a competitor, price or outcome. "
    "If the evidence is thin, say so and prefer a small, reversible move."
)


async def claude_committee(client, model: str, brief: dict[str, Any], precedents: list[dict[str, Any]],
                           playbook: list[dict[str, Any]]) -> Committee | None:
    payload = json.dumps({"brief": brief, "precedents": precedents, "playbook": playbook}, ensure_ascii=False)
    try:
        response = await client.beta.messages.parse(
            model=model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "high"},
            output_format=Committee,
            system=SYSTEM,
            messages=[{"role": "user", "content": (
                "Here is the evidence. Let the CFO, Growth and Skeptic each speak once, then choose "
                "one gift: a discount code, an annual plan, a new tier, or hold. Prices are monthly "
                f"in the company's currency.\n\n<evidence>\n{payload}\n</evidence>"
            )}],
        )
    except Exception:  # noqa: BLE001 - the rule-based committee takes over
        return None
    if response.stop_reason == "refusal":
        return None
    return response.parsed_output


def rule_committee(brief: dict[str, Any], precedents: list[dict[str, Any]], playbook: list[dict[str, Any]]) -> Committee:
    """No model: pick from the playbook in the open, so judges can follow every step."""
    by_kind = {row["kind"]: row for row in playbook}
    raises = by_kind.get("price_up")
    added = by_kind.get("tier_added")
    cuts = by_kind.get("price_down")
    recent_up = [p for p in precedents if p["kind"] == "price_up" and p["verdict"] == "nice"]

    if recent_up and raises and raises["rate"] >= 0.5:
        target = sorted(recent_up, key=lambda p: p["date"])[-1]
        gift = Gift(
            kind="discount",
            title=f"Switch-over discount for {target['company']} users",
            claus_says=f"{target['company']} raised prices and it held. Their users are shopping around, so let's leave a gift by the chimney.",
            rationale=(f"Price rises held in {raises['held']} of {raises['tried']} cases "
                       f"({', '.join(raises['precedents'])}), so the market accepts them, but each one sends "
                       f"some users looking. {target['id']} is the latest. A one-time discount wins them without "
                       "cutting your list price."),
            precedents=list(dict.fromkeys([target["id"], *raises["precedents"]]))[:6],
            discount_percent=20,
            confidence=round(sum(raises["range"]) / 2, 2),
            risks=["Discount hunters may churn after the first period", "Few precedents: treat the range as wide"],
        )
    elif added and added["rate"] >= 0.5:
        gift = Gift(
            kind="annual_plan",
            title="Annual plan, two months free",
            claus_says="New tiers kept their place on the nice list. An annual plan is the gentlest one to add.",
            rationale=f"Added tiers held in {added['held']} of {added['tried']} cases ({', '.join(added['precedents'])}).",
            precedents=added["precedents"][:6],
            monthly_price=None,
            confidence=round(sum(added["range"]) / 2, 2),
            risks=["Annual billing delays cash from monthly upgrades"],
        )
    else:
        gift = Gift(
            kind="hold",
            title="Hold your prices this season",
            claus_says="The list is short this year. Hold steady and let me keep watching.",
            rationale=("Not enough moves held to recommend one with confidence"
                       + (f"; price cuts were rolled back in {cuts['tried'] - cuts['held']} of {cuts['tried']} cases" if cuts else "")
                       + "."),
            precedents=[p["id"] for p in precedents][:6],
            confidence=0.4,
            risks=["Waiting has a cost if a competitor moves first"],
        )
    voices = [
        Voice(role="cfo", says="Protect the list price. A one-time gift is cheaper than a permanent cut."),
        Voice(role="growth", says="Switchers decide in the first weeks after a competitor moves. Act now."),
        Voice(role="skeptic", says="Small sample. Show the range, not a promise."),
    ]
    return Committee(voices=voices, gift=gift)

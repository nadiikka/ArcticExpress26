"""Read pricing tiers out of a pricing page (today's or an archived one).

Claude does it when it's available; a careful heuristic does it otherwise, so the
pipeline never stops because a model is unavailable."""

from __future__ import annotations

import re

from pydantic import BaseModel

PRICE = re.compile(r"(?:[$€£]\s?(\d{1,4}(?:[.,]\d{1,2})?)|(\d{1,4}(?:[.,]\d{1,2})?)\s?(?:€|eur|usd))", re.I)
YEARLY = re.compile(r"/\s?(?:yr|year)|per year|annual(?:ly)?|billed yearly", re.I)
FREE = re.compile(r"^\s*(?:#+\s*)?(free|starter free|basic free)\b", re.I)
HEADING = re.compile(r"^\s*(?:#{1,4}\s*)?([A-Z][\w+ &-]{1,28})\s*$")
# Headings that label a section or a badge, not a plan ("MOST POPULAR", "Fireflies pricing plans")
NOT_A_TIER = re.compile(r"popular|pricing|prices?\b|plans?\b|compare|faq|volume|minimum|after\b|save|billed|per\b", re.I)


class Tier(BaseModel):
    name: str
    monthly_price: float  # 0 for a free tier; yearly prices divided by 12


class Tiers(BaseModel):
    tiers: list[Tier]


def heuristic_tiers(text: str) -> dict[str, float]:
    """Find 'Name ... $12/mo' patterns. Tier name = the nearest short heading above the price."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    tiers: dict[str, float] = {}
    last_heading = ""
    for i, line in enumerate(lines):
        if FREE.match(line):
            tiers.setdefault(FREE.match(line).group(1).title(), 0.0)
            continue
        heading = HEADING.match(line)
        if heading and not PRICE.search(line):
            name = heading.group(1).strip()
            if not NOT_A_TIER.search(name):
                last_heading = name
            continue
        match = PRICE.search(line)
        if not match or not last_heading or last_heading in tiers:
            continue
        value = float((match.group(1) or match.group(2)).replace(",", "."))
        context = " ".join(lines[i:i + 2])
        if YEARLY.search(context) and value > 30:
            value = round(value / 12, 2)
        if 1 <= value < 5000:  # sub-1 "prices" are per-minute or per-credit rates, not plans
            tiers[last_heading] = value
    return tiers


async def claude_tiers(client, model: str, page_text: str, company: str) -> dict[str, float] | None:
    """Structured extraction with Claude. Returns None if Claude declines or fails."""
    try:
        response = await client.messages.parse(
            model=model,
            max_tokens=4000,
            output_config={"effort": "low"},
            output_format=Tiers,
            messages=[{
                "role": "user",
                "content": (
                    f"This is {company}'s pricing page, possibly an archived copy. List each pricing tier "
                    "with its monthly price in the page's currency (0 for free; divide yearly-only prices "
                    "by 12). Skip add-ons and enterprise 'contact us' tiers without a price.\n\n"
                    f"<page>\n{page_text[:12000]}\n</page>"
                ),
            }],
        )
    except Exception:  # noqa: BLE001 - extraction falls back to the heuristic
        return None
    if response.stop_reason == "refusal" or response.parsed_output is None:
        return None
    return {t.name.strip(): round(t.monthly_price, 2) for t in response.parsed_output.tiers if t.name.strip()}

"""Demo mode: a fictional market (AI meeting-notes tools) so the app works without keys.
Every company and number here is invented, and the UI says so."""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

from .precedents import Version

TODAY = date(2026, 12, 3)

COMPETITORS = [
    {"name": "Recapo", "url": "https://recapo.example/pricing"},
    {"name": "Minutemint", "url": "https://minutemint.example/pricing"},
    {"name": "Scribblebot", "url": "https://scribblebot.example/pricing"},
    {"name": "Echonote", "url": "https://echonote.example/pricing"},
]


def _months(n: int) -> list[date]:
    first = date(TODAY.year, TODAY.month, 1)
    out = []
    for i in range(n, -1, -1):
        y, m = first.year, first.month - i
        while m <= 0:
            m += 12
            y -= 1
        out.append(date(y, m, 1))
    return out


def _timeline(company: str, plan: dict[int, dict[str, float]]) -> list[Version]:
    """plan: month index -> tiers from then on."""
    months = _months(17)
    url = next(c["url"] for c in COMPETITORS if c["name"] == company)
    current: dict[str, float] = {}
    out = []
    for i, day in enumerate(months):
        if i in plan:
            current = dict(plan[i])
        out.append(Version(snapshot_at=day.isoformat(), tiers=dict(current), source_url=url))
    return out


def histories() -> dict[str, list[Version]]:
    return {
        # Raised Pro and it held: a nice move.
        "Recapo": _timeline("Recapo", {0: {"Free": 0, "Pro": 12, "Business": 24}, 9: {"Free": 0, "Pro": 15, "Business": 24}}),
        # Cut Pro to grab share, rolled it back four months later: naughty.
        "Minutemint": _timeline("Minutemint", {0: {"Starter": 8, "Pro": 20}, 5: {"Starter": 8, "Pro": 14}, 9: {"Starter": 8, "Pro": 20}}),
        # Removed the free tier and never brought it back: nice.
        "Scribblebot": _timeline("Scribblebot", {0: {"Free": 0, "Plus": 9, "Team": 19}, 6: {"Plus": 9, "Team": 19}}),
        # Added a Team tier (nice); raised Pro late, which the live page shows as reverted.
        "Echonote": _timeline("Echonote", {0: {"Pro": 10}, 4: {"Pro": 10, "Team": 22}, 13: {"Pro": 13, "Team": 22}}),
    }


def live_pages() -> dict[str, dict[str, float]]:
    """What the live pricing pages say today. Echonote quietly went back to 10: the audit catches it."""
    return {
        "Recapo": {"Free": 0, "Pro": 15, "Business": 24},
        "Minutemint": {"Starter": 8, "Pro": 20},
        "Scribblebot": {"Plus": 9, "Team": 19},
        "Echonote": {"Pro": 10, "Team": 22},
    }


def revenue() -> dict[str, float]:
    """Your daily revenue (euros) over 18 months, with a lift after Recapo's price rise."""
    rng = random.Random(7)
    recapo_rise = _months(17)[9]
    minutemint_cut = _months(17)[5]
    out = {}
    day = _months(17)[0]
    while day <= TODAY:
        base = 180 + 0.12 * (day - _months(17)[0]).days + 25 * math.sin(day.toordinal() / 9)
        if day >= recapo_rise:
            base *= 1.18
        if minutemint_cut <= day < _months(17)[9]:
            base *= 0.9
        out[day.isoformat()] = round(max(0, base + rng.gauss(0, 18)), 2)
        day += timedelta(days=1)
    return out

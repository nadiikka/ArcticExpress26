"""Checking it twice. No claim reaches the report unchecked:

1. Citation check: does each move's source actually name the company?
2. Live check: Keenable fetches each competitor's pricing page today (max_age_hours=0),
   and a price change the live page contradicts is flagged.
3. Recommendation check: does every recommendation rest on moves that passed?"""

from __future__ import annotations

import re
from typing import Any

from .evidence import Ledger


def _mentions(text: str, company: str) -> bool:
    words = [w for w in re.split(r"[\s.\-]+", company.lower()) if len(w) > 2 and w not in ("the", "inc", "app")]
    text = text.lower()
    return any(w in text for w in words) if words else company.lower() in text


def check_citations(moves: list[dict[str, Any]], ledger: Ledger) -> None:
    for m in moves:
        if m["source"] == "pricing_history":
            m["check_status"], m["check"] = "sourced", "read from the competitor's own pricing page"
            continue
        named = [e for e in m["evidence"] if (ev := ledger.get(e)) and _mentions(f"{ev.title} {ev.url} {ev.snippet}", m["company"])]
        if named:
            m["check_status"], m["check"] = "sourced", f"{len(named)} source{'s' if len(named) > 1 else ''} name {m['company']}"
        else:
            m["check_status"], m["check"] = "weak", f"no cited source names {m['company']}"


def check_live(moves: list[dict[str, Any]], live_tiers: dict[str, dict[str, float]]) -> list[str]:
    """Compare price changes with today's live pricing page. Returns the ids it corrected."""
    corrected = []
    for m in moves:
        if m["kind"] != "pricing" or "tier" not in m or m["company"] not in live_tiers:
            continue
        tiers = {" ".join(k.lower().split()): p for k, p in live_tiers[m["company"]].items()}
        key = " ".join(m["tier"].lower().split())
        if key not in tiers or m.get("after") is None:
            continue
        now = tiers[key]
        if m.get("before") is not None and abs(now - m["before"]) < 0.5 and m["outcome"] != "reversed":
            m["outcome"], m["outcome_label"] = "reversed", "reversed"
            m["outcome_note"] = f"Caught on the live page today: back at {m['before']:g}"
            m["check"] = "live page contradicts the history"
            corrected.append(m["id"])
        elif abs(now - m["after"]) < 0.5:
            m["check"] += "; confirmed on the live page today"
    return corrected


def check_recommendations(recs: list[dict[str, Any]], moves: list[dict[str, Any]]) -> None:
    by_id = {m["id"]: m for m in moves}
    for r in recs:
        cited = [by_id[p] for p in r.get("precedents", []) if p in by_id]
        sourced = [m for m in cited if m["check_status"] == "sourced"]
        if not cited:
            r["check_status"], r["check"] = "weak", "cites no moves from this report"
        elif len(sourced) == len(cited):
            r["check_status"], r["check"] = "supported", f"all {len(cited)} cited moves are sourced"
        else:
            r["check_status"], r["check"] = "partly", f"{len(sourced)} of {len(cited)} cited moves are sourced"
        r["precedents"] = [p for p in r.get("precedents", []) if p in by_id]

"""Claus, the founder's agent.

1. Ask: he answers questions about the report from its evidence only, citing ids, and may
   propose an action (start watching, create a discount, an annual plan or a new tier).
2. Act: a proposed action runs only after the founder confirms it in the UI.
3. Brief: while watching, he reads what the Keenable monitors found and says what it means
   for the founder, against the report's moves and recommendations."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from .llm import Claude


class Action(BaseModel):
    type: Literal["none", "watch", "discount", "annual_plan", "new_tier"]
    title: str = Field(description="What will be created, e.g. '20% switch-over discount for Fireflies users'")
    why: str = Field(description="One sentence, citing move ids")
    companies: list[str] = Field(description="For watch: which competitors; empty means all")
    discount_percent: int | None = None
    monthly_price: float | None = None


class Reply(BaseModel):
    answer: str = Field(description="Plain, short answer of at most 4 sentences, citing ids like M4 or E12 inline")
    cites: list[str] = Field(description="Every move or evidence id the answer relies on")
    action: Action = Field(description="An action to offer the founder, or type 'none'")


class Alert(BaseModel):
    company: str
    what_changed: str = Field(description="One sentence, factual")
    why_it_matters: str = Field(description="One sentence for this founder, linking to report moves (M…) or recommendations")
    suggested_action: str = Field(description="One short imperative, or 'Nothing yet'")
    urls: list[str]


class Briefing(BaseModel):
    headline: str = Field(description="One sentence from Claus: the most important thing since the report")
    alerts: list[Alert]


ASK_SYSTEM = (
    "You are Claus, a founder's market agent. Answer from the report below only: its moves, "
    "outcomes, scenarios, recommendations and sources. Cite move ids (M3) and evidence ids (E12). "
    "If the report doesn't say, say so plainly. Be brief and friendly, never salesy. You can offer "
    "one action when it helps: 'watch' (Keenable monitors on competitors), or in the founder's "
    "CREEM store 'discount', 'annual_plan' or 'new_tier'. Only offer an action when the founder "
    "asks for one or it clearly follows; the founder confirms it before anything happens."
)


def report_context(events: list[dict[str, Any]], max_evidence: int = 120) -> str:
    by_type = {e["type"]: e for e in events}
    start, moves = by_type.get("start", {}), by_type.get("moves", {}).get("items", [])
    analysis = {k: v for k, v in by_type.get("analysis", {}).items() if k not in ("type", "t", "replay")}
    used = {e for m in moves for e in m["evidence"] + m["outcome_evidence"]}
    evidence = [e for e in by_type.get("evidence", {}).get("items", []) if e["id"] in used][:max_evidence]
    return json.dumps({
        "founder": start.get("profile"), "competitors": start.get("competitors"), "as_of": start.get("as_of"),
        "moves": [{k: m.get(k) for k in ("id", "company", "kind", "date", "title", "detail", "outcome", "outcome_note",
                                         "evidence", "check")} for m in moves],
        "playbook": by_type.get("playbook", {}).get("rows"), "analysis": analysis,
        "hindsight": {k: v for k, v in by_type.get("hindsight", {}).items() if k not in ("type", "t")} or None,
        "sources": [{"id": e["id"], "title": e["title"], "url": e["url"], "date": (e.get("published_at") or "")[:10],
                     "snippet": e["snippet"][:300]} for e in evidence],
    }, ensure_ascii=False)


async def ask(claude: Claude, events: list[dict[str, Any]], message: str, history: list[dict[str, str]]) -> Reply | None:
    convo = "\n".join(f"{h['role']}: {h['text']}" for h in history[-8:])
    return await claude.parse(Reply, ASK_SYSTEM, (
        f"<report>\n{report_context(events)}\n</report>\n\n"
        + (f"<conversation>\n{convo}\n</conversation>\n\n" if convo else "")
        + f"The founder says: {message}"), effort="medium", max_tokens=4000)


async def brief(claude: Claude, events: list[dict[str, Any]], items: list[dict[str, Any]]) -> Briefing | None:
    fresh = [i for i in items if i.get("kind") != "baseline"]
    if not fresh:
        return None
    return await claude.parse(Briefing, (
        "You are Claus, a founder's market agent, reporting what changed since their report. Use only "
        "the monitor findings given; connect each to the report's moves and recommendations; skip "
        "findings that don't matter for this founder. Be brief."), (
        f"<report>\n{report_context(events, max_evidence=40)}\n</report>\n\n"
        f"<monitor_findings>\n{json.dumps(fresh, ensure_ascii=False)}\n</monitor_findings>"),
        effort="medium", max_tokens=4000)

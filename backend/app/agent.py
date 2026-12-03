"""The watch briefing: Claude reads what the Keenable monitors found and says what it means
for the founder, against the report's moves and recommendations."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from .llm import Claude


class Alert(BaseModel):
    company: str
    what_changed: str = Field(description="One sentence, factual")
    why_it_matters: str = Field(description="One sentence for this founder, linking to report moves (M…) or recommendations")
    suggested_action: str = Field(description="One short imperative, or 'Nothing yet'")
    urls: list[str]


class Briefing(BaseModel):
    headline: str = Field(description="One sentence: the most important thing since the report")
    alerts: list[Alert]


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


async def brief(claude: Claude, events: list[dict[str, Any]], items: list[dict[str, Any]]) -> Briefing | None:
    fresh = [i for i in items if i.get("kind") != "baseline"]
    if not fresh:
        return None
    return await claude.parse(Briefing, (
        "You brief a founder on what changed in their market since their report. Use only "
        "the monitor findings given; connect each to the report's moves and recommendations; skip "
        "findings that don't matter for this founder. Be brief."), (
        f"<report>\n{report_context(events, max_evidence=40)}\n</report>\n\n"
        f"<monitor_findings>\n{json.dumps(fresh, ensure_ascii=False)}\n</monitor_findings>"),
        effort="medium", max_tokens=4000)

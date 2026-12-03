"""Market moves and what happened next.

A move is anything a competitor did that a founder could copy or answer: a price change,
a launch, a round, hiring or layoffs, a new position, a partnership, a new market. Each
move keeps the evidence it came from, and its outcome is read only from what was
published after it."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from .evidence import Ledger
from .extract import claude_tiers, heuristic_tiers
from .keenable import Keenable, KeenableError
from .llm import Claude
from .precedents import Version, detect_changes, wilson

KIND_LABELS = {
    "pricing": "Pricing change",
    "launch": "Product launch",
    "funding": "Funding round",
    "hiring": "Hiring push",
    "layoffs": "Layoffs",
    "positioning": "New positioning",
    "partnership": "Partnership",
    "expansion": "New market",
    "acquisition": "Acquisition",
}
OUTCOME_LABELS = {
    "held": "held",
    "grew": "followed by growth",
    "reversed": "reversed",
    "stalled": "followed by trouble",
    "unclear": "no clear outcome yet",
    "too_recent": "too recent to judge",
}
WORKED = {"held", "grew"}
FAILED = {"reversed", "stalled"}

# What Claus searches for each competitor. One search per topic keeps it to 5 calls each.
TOPICS = {
    "product": "{name} launches new product or feature",
    "pricing": "{name} pricing change, new plan or price increase",
    "funding": "{name} raises funding round",
    "team": "{name} hiring, layoffs or new executive",
    "deals": "{name} partnership, acquisition or expansion into a new market",
}


class Move(BaseModel):
    kind: Literal["pricing", "launch", "funding", "hiring", "layoffs", "positioning", "partnership",
                  "expansion", "acquisition"]
    date: str = Field(description="When it happened, YYYY-MM-DD or YYYY-MM")
    title: str = Field(description="What they did, under 12 words")
    detail: str = Field(description="One or two factual sentences, with numbers when the source gives them")
    evidence: list[str] = Field(description="Ids of the sources that report the move")
    outcome: Literal["held", "grew", "reversed", "stalled", "unclear", "too_recent"] = Field(
        description="From LATER sources only: held (still in place), grew (growth, a new round or expansion "
                    "followed), reversed (undone), stalled (layoffs, shutdown or bad press followed), "
                    "unclear, or too_recent (under 2 months ago)")
    outcome_note: str = Field(description="What happened next and when, in one sentence; empty if unclear")
    outcome_evidence: list[str] = Field(description="Ids of the later sources behind the outcome")


class Moves(BaseModel):
    moves: list[Move]


MOVES_SYSTEM = (
    "You are a market analyst building a timeline of one company's strategic moves from web "
    "sources. List only moves the sources state, with the source ids. Ignore pages about other "
    "companies. For each move, judge what happened next using ONLY sources dated after it; if "
    "none say, the outcome is unclear. Never invent numbers, dates or outcomes."
)


async def gather_news(kn: Keenable, comp: dict[str, Any], ledger: Ledger, *, since: date, as_of: date | None,
                      sem: asyncio.Semaphore) -> int:
    """Five searches per competitor. In a backtest (as_of), the web is searched as it stood then."""
    async def one(topic: str, template: str) -> int:
        async with sem:
            try:
                results = await kn.search(template.format(name=comp["name"]), max_results=8,
                                          published_after=since.isoformat(),
                                          query_time=as_of.isoformat() if as_of else None,
                                          snippet_max_length=700)
            except KeenableError:
                return 0
        for r in results:
            ledger.add(url=r["url"], title=r["title"], snippet=r["snippet"], published_at=r["published_at"],
                       company=comp["name"], topic=topic, source="search")
        return len(results)

    counts = await asyncio.gather(*(one(t, q) for t, q in TOPICS.items()))
    return sum(counts)


async def pricing_history(kn: Keenable, claude: Claude, comp: dict[str, Any], ledger: Ledger, *, today: date,
                          days: int, snapshots: int, sem: asyncio.Semaphore) -> tuple[list[Version], bool]:
    """The competitor's prices over time. Time Machine reads archived pricing pages; when it
    isn't enabled, point-in-time search (query_time) reads what the index held on each date.
    Returns (versions, partial): partial means snippets, not whole pages."""
    host = comp["url"].split("://")[-1].split("/")[0].removeprefix("www.")
    pricing_url = f"https://{host}/pricing"

    async def tiers_from(text: str) -> dict[str, float]:
        return (await claude_tiers(claude, text, comp["name"])) or heuristic_tiers(text)

    # Time Machine keeps the exact address it crawled, so try the page with and without www.
    for url in (f"https://www.{host}/pricing", pricing_url):
        try:
            async with sem:
                found = await kn.versions(url, date_from=(today - timedelta(days=days)).isoformat(),
                                          date_to=today.isoformat())
        except KeenableError:
            break  # not enabled on this account: read point-in-time search instead
        if not found:
            continue
        versions: list[Version] = []
        for v in _spread(found, snapshots):
            async with sem:
                try:
                    page = await kn.page_as_of(url, v["snapshot_at"])
                except KeenableError:
                    continue
            if page and page["content"]:
                tiers = await tiers_from(page["content"])
                if tiers:
                    versions.append(Version(v["snapshot_at"][:10], tiers, url))
        if versions:
            return versions, False

    dates = [today - timedelta(days=round(days * (snapshots - 1 - i) / (snapshots - 1))) for i in range(snapshots)]

    async def at(day: date) -> Version | None:
        async with sem:
            try:
                results = await kn.search(f"{comp['name']} pricing plans and monthly prices", site=host,
                                          query_time=day.isoformat(), max_results=5, snippet_max_length=1500)
            except KeenableError:
                return None
        text = "\n\n".join(f"## {r['title']}\n{r['snippet']}" for r in results)
        if not text.strip():
            return None
        tiers = await tiers_from(text)
        return Version(day.isoformat(), tiers, results[0]["url"]) if tiers else None

    got = await asyncio.gather(*(at(d) for d in dates))
    return [v for v in got if v], True


def pricing_moves(comp: dict[str, Any], versions: list[Version], ledger: Ledger, partial: bool) -> list[dict[str, Any]]:
    """Turn a price history into moves with a hard outcome: did the change hold?"""
    snap_ids = {}
    for v in versions:
        snap_ids[v.snapshot_at] = ledger.add(
            url=v.source_url, title=f"{comp['name']} pricing as of {v.snapshot_at}",
            snippet=", ".join(f"{k}: {p:g}" for k, p in v.tiers.items()), published_at=v.snapshot_at,
            company=comp["name"], topic=f"history {v.snapshot_at}", source="history")
    out = []
    for c in detect_changes(comp["name"], versions, partial=partial):
        outcome = {"nice": "held", "naughty": "reversed"}.get(c.verdict, "too_recent")
        later = [snap_ids[v.snapshot_at] for v in versions if v.day > _d(c.date)]
        out.append(_move(comp["name"], "pricing", c.date, _pricing_title(c), (
            f"{c.tier}: {_fmt(c.before)} to {_fmt(c.after)} a month, seen between {c.before_date} and {c.date}."),
            [snap_ids[c.before_date], snap_ids[c.date]], outcome,
            c.verdict_reason.capitalize() if c.verdict_reason else "", later[-1:], "pricing_history",
            tier=c.tier, before=c.before, after=c.after))
    return out


async def extract_moves(claude: Claude, comp: dict[str, Any], ledger: Ledger, today: date) -> list[dict[str, Any]]:
    sources = [e for e in ledger.of(comp["name"]) if e.source == "search"]
    if not sources:
        return []
    sources.sort(key=lambda e: e.published_at or "")
    parsed = await claude.parse(Moves, MOVES_SYSTEM, (
        f"Company: {comp['name']} ({comp['url']}). Today is {today.isoformat()}.\n"
        "List its strategic moves from the last two years. Skip pricing moves unless a source "
        "states the exact change.\n\n" + "\n\n".join(e.brief(700) for e in sources)), max_tokens=8000)
    if parsed is None:
        return []
    valid = set(ledger.items)
    out = []
    for m in parsed.moves:
        ev = [e for e in m.evidence if e in valid]
        if not ev:  # a move with no real source is dropped, never shown
            continue
        outcome = m.outcome
        if outcome not in ("too_recent",) and _months_ago(m.date, today) < 2:
            outcome = "too_recent"
        out.append(_move(comp["name"], m.kind, m.date, m.title, m.detail, ev, outcome, m.outcome_note,
                         [e for e in m.outcome_evidence if e in valid], "news"))
    return out


def number_moves(moves: list[dict[str, Any]]) -> list[dict[str, Any]]:
    moves.sort(key=lambda m: (m["date"], m["company"]))
    for i, m in enumerate(moves, 1):
        m["id"] = f"M{i}"
    return moves


def playbook(moves: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each kind of move: how often it worked, with an 80% Wilson range."""
    rows = []
    for kind, label in KIND_LABELS.items():
        judged = [m for m in moves if m["kind"] == kind and m["outcome"] in WORKED | FAILED]
        if not judged:
            continue
        worked = sum(m["outcome"] in WORKED for m in judged)
        low, high = wilson(worked, len(judged))
        effects = [m["revenue_effect_pct"] for m in judged if m.get("revenue_effect_pct") is not None]
        rows.append({"kind": kind, "label": label, "tried": len(judged), "worked": worked,
                     "rate": round(worked / len(judged), 2), "range": [round(low, 2), round(high, 2)],
                     "moves": [m["id"] for m in judged],
                     "your_revenue_after": round(sum(effects) / len(effects), 1) if effects else None})
    rows.sort(key=lambda r: (-r["tried"], -r["rate"]))
    return rows


def _move(company: str, kind: str, when: str, title: str, detail: str, evidence: list[str], outcome: str,
          outcome_note: str, outcome_evidence: list[str], source: str, **extra: Any) -> dict[str, Any]:
    return {"id": "", "company": company, "kind": kind, "kind_label": KIND_LABELS.get(kind, kind), "date": when,
            "title": title, "detail": detail, "evidence": evidence, "outcome": outcome,
            "outcome_label": OUTCOME_LABELS[outcome], "outcome_note": outcome_note,
            "outcome_evidence": outcome_evidence, "source": source, "check": "", "check_status": "",
            "revenue_effect_pct": None, **extra}


def _pricing_title(c) -> str:
    if c.kind == "price_up":
        return f"Raised {c.tier} to {_fmt(c.after)}"
    if c.kind == "price_down":
        return f"Cut {c.tier} to {_fmt(c.after)}"
    if c.kind in ("tier_added", "free_added"):
        return f"Added the {c.tier} plan"
    return f"Removed the {c.tier} plan"


def _fmt(v: float | None) -> str:
    return "none" if v is None else f"{v:g}"


def _d(value: str) -> date:
    value = value[:10]
    return date.fromisoformat(value if len(value) == 10 else f"{value[:7]}-01")


def _months_ago(value: str, today: date) -> float:
    try:
        return (today - _d(value)).days / 30.4
    except ValueError:
        return 99.0


def _spread(items: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    items = sorted(items, key=lambda v: v["snapshot_at"])
    if len(items) <= n:
        return items
    step = (len(items) - 1) / (n - 1)
    return [items[round(i * step)] for i in range(n)]

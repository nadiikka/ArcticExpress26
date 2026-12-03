"""The analysis as a stream of events, one station at a time.

prepare(): the founder's URL -> profile and competitors (the founder confirms them).
run():     market -> news -> prices -> moves -> check -> sales -> analysis [-> hindsight]

Claus, the assistant on the page, narrates each step from the `claus` field of the events."""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import date, timedelta
from typing import Any, AsyncIterator

from .analysis import analyse
from .audit import check_citations, check_live, check_recommendations
from .backtest import what_happened
from .config import Settings
from . import store
from .creem import Creem, CreemError
from .evidence import Ledger
from .extract import claude_tiers, heuristic_tiers
from .keenable import Keenable, KeenableError
from .llm import make_claude
from .moves import extract_moves, gather_news, number_moves, playbook, pricing_history, pricing_moves
from .precedents import daily_revenue, revenue_effect
from .profile import find_competitors, host_of, looks_like_address, normalise_url, read_profile

STATIONS = [
    {"key": "news", "label": "News", "sub": "two years, five topics"},
    {"key": "prices", "label": "Prices", "sub": "over time"},
    {"key": "moves", "label": "Moves", "sub": "and what followed"},
    {"key": "check", "label": "Check", "sub": "sources and live pages"},
    {"key": "sales", "label": "Your sales", "sub": "from CREEM"},
    {"key": "analysis", "label": "Scenarios", "sub": "and what to do"},
]
BACKTEST_STATION = {"key": "hindsight", "label": "Hindsight", "sub": "what really happened"}


class NotReady(RuntimeError):
    pass


class NotFound(RuntimeError):
    """The founder's address can't be read: said in plain words, shown as is."""


def step(station: str, status: str, note: str = "", claus: str = "") -> dict[str, Any]:
    return {"type": "step", "station": station, "status": status, "note": note, "claus": claus}


async def prepare(settings: Settings, url: str) -> dict[str, Any]:
    """Read the founder's site and find competitors. Raises NotReady if a key is missing."""
    claude = make_claude(settings)
    if not settings.keenable_live or claude is None:
        raise NotReady("Live analysis isn't switched on here. Watch a recorded run instead.")
    if not looks_like_address(url):
        raise NotFound("That doesn't look like a website address. Type it like yourcompany.com.")
    ledger = Ledger()
    draft_id = f"draft-{uuid.uuid4().hex[:10]}"
    async with Keenable(settings, session_id=draft_id) as kn:
        profile = await read_profile(kn, claude, url, ledger)
        if profile is None:
            raise NotFound(f"We couldn't open {host_of(url)}. Check the address is right and the site is online, "
                           "then try again.")
        competitors = await find_competitors(kn, claude, profile, url, ledger, settings.max_competitors)
        usage = dict(kn.usage)
    return {"draft_id": draft_id, "url": normalise_url(url), "profile": profile.model_dump(),
            "competitors": competitors, "evidence": ledger.to_list(),
            "usage": {"keenable": usage, "claude": dict(claude.usage)}}


async def run(settings: Settings, draft: dict[str, Any], competitors: list[dict[str, Any]], question: str,
              as_of: str | None) -> AsyncIterator[dict[str, Any]]:
    run_id = f"run-{uuid.uuid4().hex[:10]}"
    started = time.monotonic()
    claude = make_claude(settings)
    profile = draft["profile"]
    today = date.fromisoformat(as_of) if as_of else date.today()
    since = today - timedelta(days=settings.history_days)
    stations = STATIONS + ([BACKTEST_STATION] if as_of else [])
    yield {"type": "start", "run_id": run_id, "profile": profile, "url": draft["url"], "competitors": competitors,
           "question": question, "as_of": as_of, "today": today.isoformat(), "stations": stations}
    if claude is None or not settings.keenable_live:
        yield {"type": "error", "message": "Live analysis isn't switched on here. Watch a recorded run instead."}
        return

    ledger = Ledger(draft.get("evidence"))
    sem = asyncio.Semaphore(4)  # Keenable allows 5 calls at once; keep one spare
    moves: list[dict[str, Any]] = []
    async with Keenable(settings, session_id=run_id) as kn:
        # News: five topics per competitor, as the web stood on `today` in a backtest
        yield step("news", "start", f"Searching {len(competitors)} competitors across five topics",
                   f"Reading what {', '.join(c['name'] for c in competitors[:3])} did since {since:%B %Y}…")
        counts = await asyncio.gather(*(gather_news(kn, c, ledger, since=since, as_of=today if as_of else None, sem=sem)
                                        for c in competitors))
        yield step("news", "done", f"{sum(counts)} articles and pages")

        # Prices over time
        yield step("prices", "start", "Reading pricing pages over time",
                   "Now their pricing pages, month by month.")
        histories = await asyncio.gather(*(pricing_history(kn, claude, c, ledger, today=today,
                                                           days=settings.history_days,
                                                           snapshots=settings.snapshots_per_competitor, sem=sem)
                                           for c in competitors))
        archived = [c["name"] for c, (vs, partial) in zip(competitors, histories) if vs and not partial]
        searched = [c["name"] for c, (_, partial) in zip(competitors, histories) if partial]
        if searched:
            yield step("prices", "warn", f"No Time Machine archive for {', '.join(searched)}: "
                       "their prices come from point-in-time search")
        for comp, (versions, partial) in zip(competitors, histories):
            moves.extend(pricing_moves(comp, versions, ledger, partial))
        yield {"type": "prices", "items": [{"company": c["name"], "partial": p,
                                            "versions": [{"date": v.snapshot_at, "tiers": v.tiers} for v in vs]}
                                           for c, (vs, p) in zip(competitors, histories)]}
        yield step("prices", "done", f"{sum(len(v) for v, _ in histories)} price snapshots"
                   + (f", {len(archived)} from Time Machine" if archived else ""))

        # Moves and what followed
        yield step("moves", "start", "Turning sources into a timeline of moves",
                   "Lining up who did what, and what happened next.")
        found = await asyncio.gather(*(extract_moves(claude, c, ledger, today) for c in competitors))
        for f in found:
            moves.extend(f)
        number_moves(moves)
        yield step("moves", "done", f"{len(moves)} moves")

        # Check it twice
        yield step("check", "start", "Checking every source, then today's live pages",
                   "Checking it twice: do the sources really say this?")
        check_citations(moves, ledger)
        corrected: list[str] = []
        if not as_of:  # a backtest must not peek at today
            live_tiers = await _live_tiers(kn, claude, competitors, ledger)
            corrected = check_live(moves, live_tiers)
        weak = sum(m["check_status"] == "weak" for m in moves)
        yield {"type": "moves", "items": moves, "corrected": corrected}
        yield step("check", "done", f"{len(moves) - weak} sourced, {weak} weak"
                   + (f", {len(corrected)} corrected by the live page" if corrected else ""))
        keenable_usage = dict(kn.usage)

        # Your sales from CREEM
        yield step("sales", "start", "Reading your sales in CREEM", "Now your own numbers.")
        sales, creem_usage = await _sales(settings, moves, today, draft["url"])
        yield {"type": "sales", **sales}
        yield step("sales", "done", sales["note"])

        book = playbook(moves)
        yield {"type": "playbook", "rows": book}

        # Drivers, scenarios, recommendations
        yield step("analysis", "start", "Drivers, scenarios and three recommendations",
                   "Thinking it through: the forces, four futures, and your best moves.")
        result = await analyse(claude, profile=profile, competitors=competitors, moves=moves, playbook=book,
                               sales={k: v for k, v in sales.items() if k != "daily"}, question=question, as_of=as_of)
        if result is None:
            yield {"type": "error", "message": "The analysis step failed. The moves above are still valid."}
        else:
            data = result.model_dump()
            check_recommendations(data["recommendations"], moves)
            yield {"type": "analysis", **data}
            yield step("analysis", "done", data["recommendations"][0]["title"] if data["recommendations"] else "done",
                       data["claus_says"])

            if as_of:
                yield step("hindsight", "start", f"Searching what happened after {as_of}",
                           "Now the fun part: was I right?")
                hindsight = await what_happened(kn, claude, competitors, ledger, as_of, data, sem)
                if hindsight:
                    yield {"type": "hindsight", **hindsight.model_dump()}
                    yield step("hindsight", "done", hindsight.score)
                else:
                    yield step("hindsight", "warn", "Nothing published after that date to grade against")
        keenable_usage = dict(kn.usage)

    yield {"type": "evidence", "items": ledger.to_list()}
    yield {"type": "usage", "keenable": keenable_usage, "creem": creem_usage, "claude": dict(claude.usage),
           "seconds": round(time.monotonic() - started, 1), "moves": len(moves),
           "evidence": len(ledger.items), "corrected": len(corrected)}
    yield {"type": "done", "run_id": run_id}


async def _live_tiers(kn: Keenable, claude, competitors: list[dict[str, Any]], ledger: Ledger) -> dict[str, dict[str, float]]:
    urls = [f"https://{host_of(c['url'])}/pricing" for c in competitors]
    try:
        pages = await kn.fetch(urls, max_age_hours=0, max_chars=12000)
    except KeenableError:
        return {}
    by_host = {host_of(p["url"]): p for p in pages if p["content"]}
    out: dict[str, dict[str, float]] = {}
    for comp in competitors:
        page = by_host.get(host_of(comp["url"]))
        if not page:
            continue
        ledger.add(url=page["url"], title=f"{comp['name']} pricing, live today", snippet=page["content"][:1500],
                   published_at=date.today().isoformat(), company=comp["name"], topic="live", source="live")
        out[comp["name"]] = (await claude_tiers(claude, page["content"], comp["name"])) or heuristic_tiers(page["content"])
    return out


async def _sales(settings: Settings, moves: list[dict[str, Any]], today: date,
                 url: str) -> tuple[dict[str, Any], dict[str, int]]:
    if not settings.creem_live:
        return {"connected": False, "note": "CREEM not connected", "daily": {}}, {}
    try:
        async with Creem(settings) as creem:
            transactions = await creem.transactions(product_id=settings.creem_product_id or None)
            products = await creem.products()
            skip = {p.get("id") for p in products if p.get("name") == "Precedent Watch"} |                 store.products_made_for_others(settings.data_dir, url)
            # A transaction doesn't name its product, so ask CREEM for the ones to leave out
            skipped = {t.get("id") for pid in skip for t in await creem.transactions(product_id=pid, pages=2)}
            usage = dict(creem.usage)
    except CreemError:
        return {"connected": False, "note": "CREEM didn't answer", "daily": {}}, {}
    # The founder's own plans and sales. Not Precedent's Watch plan, and not plans Precedent
    # started for another company's report (one test store can serve several demo reports).
    plans = [{"name": p.get("name"), "price": round((p.get("price") or 0) / 100, 2), "currency": p.get("currency"),
              "billing": p.get("billing_period") if p.get("billing_type") == "recurring" else "one-time"}
             for p in products if p.get("id") not in skip and p.get("status", "active") == "active"]
    transactions = [t for t in transactions if t.get("id") not in skipped]
    store_note = f"{len(plans)} plans in your store" if plans else "no plans in your store yet"
    revenue = {d: v for d, v in daily_revenue(transactions).items() if d <= today.isoformat()}
    if not revenue:
        return {"connected": True, "empty": True, "daily": {}, "plans": plans,
                "note": f"{store_note}, no sales yet"}, usage
    for m in moves:
        try:
            m["revenue_effect_pct"] = revenue_effect(revenue, m["date"][:10] if len(m["date"]) >= 10 else f"{m['date'][:7]}-01")
        except ValueError:
            pass
    last30 = sum(v for d, v in revenue.items() if d > (today - timedelta(days=30)).isoformat())
    prev30 = sum(v for d, v in revenue.items() if (today - timedelta(days=60)).isoformat() < d <= (today - timedelta(days=30)).isoformat())
    return {"connected": True, "empty": False, "daily": revenue, "last_30_days": round(last30, 2),
            "previous_30_days": round(prev30, 2), "orders": len(transactions), "plans": plans,
            "note": f"{store_note}, {len(transactions)} transactions"}, usage

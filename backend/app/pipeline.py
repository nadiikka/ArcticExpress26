"""Little Claus's round, as a stream of events. Each station is one step:

chimneys -> past -> list -> twice -> sales -> gift

The frontend moves Claus to the station named in each `step` event, so the walk is the
real progress of the run, not an animation on a timer."""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import date, timedelta
from typing import Any, AsyncIterator
from urllib.parse import urlparse

from . import demo
from .committee import claude_committee, rule_committee
from .config import Settings
from .creem import Creem, CreemError
from .extract import claude_tiers, heuristic_tiers
from .keenable import Keenable, KeenableError
from .precedents import Version, apply_audit, daily_revenue, detect_changes, playbook, revenue_effect

STATIONS = ["chimneys", "past", "list", "twice", "sales", "gift"]


def step(station: str, status: str, note: str = "") -> dict[str, Any]:
    return {"type": "step", "station": station, "status": status, "note": note}


def _claude(settings: Settings):
    if not settings.claude_live:
        return None
    try:
        from anthropic import AsyncAnthropic
        return AsyncAnthropic()
    except Exception:  # noqa: BLE001 - no credentials: run without Claude
        return None


async def run(settings: Settings, brief: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
    run_id = f"run-{uuid.uuid4().hex[:10]}"
    started = time.monotonic()
    live = settings.keenable_live and brief.get("mode") != "demo"
    yield {"type": "start", "run_id": run_id, "demo": not live, "brief": brief, "stations": STATIONS}
    if live:
        async for event in _live(settings, brief, run_id, started):
            yield event
    else:
        async for event in _demo(settings, brief, run_id, started):
            yield event


async def _demo(settings: Settings, brief: dict[str, Any], run_id: str, started: float) -> AsyncIterator[dict[str, Any]]:
    pause = 0.0 if brief.get("fast") else 1.6
    yield step("chimneys", "start", "Peeking down chimneys (demo market: fictional companies)")
    await asyncio.sleep(pause)
    yield {"type": "competitors", "items": demo.COMPETITORS}
    yield step("chimneys", "done", f"{len(demo.COMPETITORS)} competitors found")

    yield step("past", "start", "Reading past Christmases with Time Machine")
    await asyncio.sleep(pause)
    histories = demo.histories()
    for name, versions in histories.items():
        yield {"type": "history", "company": name, "versions": [v.__dict__ for v in versions]}
    yield step("past", "done", f"{sum(len(v) for v in histories.values())} snapshots read")

    # Demo mode makes no API calls, so it reports none.
    usage = {"keenable": {}, "creem": {}, "claude": 0, "demo": True}
    async for event in _assemble(settings, brief, run_id, started, histories, demo.live_pages(),
                                 demo.revenue(), True, usage, pause):
        yield event


async def _live(settings: Settings, brief: dict[str, Any], run_id: str, started: float) -> AsyncIterator[dict[str, Any]]:
    claude = _claude(settings)
    claude_calls = 0
    async with Keenable(settings, session_id=run_id) as kn:
        yield step("chimneys", "start", "Peeking down chimneys with Keenable Search")
        try:
            competitors = await _find_competitors(kn, brief, settings.max_competitors)
        except KeenableError as exc:
            yield {"type": "error", "message": str(exc)}
            return
        yield {"type": "competitors", "items": competitors}
        yield step("chimneys", "done", f"{len(competitors)} competitors found")

        yield step("past", "start", "Reading past Christmases with Keenable Time Machine")
        histories: dict[str, list[Version]] = {}
        partial: set[str] = set()  # histories read from snippets, not whole archived pages
        sem = asyncio.Semaphore(4)  # Keenable allows 5 calls at once; keep one spare

        async def read_tiers(text: str, company: str) -> dict[str, float]:
            nonlocal claude_calls
            tiers = None
            if claude is not None:
                claude_calls += 1
                tiers = await claude_tiers(claude, settings.claude_model, text, company)
            return tiers or heuristic_tiers(text)

        async def archived(comp: dict[str, str], today: date) -> list[Version]:
            """Time Machine: the pricing page itself, month by month."""
            async with sem:
                found = await kn.versions(comp["url"], date_from=(today - timedelta(days=settings.history_days)).isoformat(),
                                          date_to=today.isoformat())
            versions: list[Version] = []
            for v in _spread(found, settings.snapshots_per_competitor):
                async with sem:
                    try:
                        page = await kn.page_as_of(comp["url"], v["snapshot_at"])
                    except KeenableError:
                        continue
                if page and page["content"]:
                    tiers = await read_tiers(page["content"], comp["name"])
                    if tiers:
                        versions.append(Version(snapshot_at=v["snapshot_at"][:10], tiers=tiers, source_url=comp["url"]))
            return versions

        async def point_in_time(comp: dict[str, str], today: date) -> list[Version]:
            """Without Time Machine: search the web as it stood on each date (query_time),
            restricted to the competitor's site, and read prices from what was indexed then."""
            host = urlparse(comp["url"]).netloc.removeprefix("www.")
            n = settings.snapshots_per_competitor
            dates = [today - timedelta(days=round(settings.history_days * (n - 1 - i) / (n - 1))) for i in range(n)]
            versions: list[Version] = []
            for day in dates:
                async with sem:
                    try:
                        results = await kn.search(f"{comp['name']} pricing plans and monthly prices", site=host,
                                                  query_time=day.isoformat(), max_results=5, snippet_max_length=1500)
                    except KeenableError:
                        continue
                text = "\n\n".join(f"## {r['title']}\n{r['snippet']}" for r in results)
                if text.strip():
                    tiers = await read_tiers(text, comp["name"])
                    if tiers:
                        versions.append(Version(snapshot_at=day.isoformat(), tiers=tiers, source_url=results[0]["url"]))
            return versions

        async def one(comp: dict[str, str]) -> tuple[str, list[Version], str]:
            today = date.today()
            try:
                return comp["name"], await archived(comp, today), ""
            except KeenableError as exc:
                if exc.code != "time_machine_not_enabled":
                    return comp["name"], [], str(exc)
            return comp["name"], await point_in_time(comp, today), "tm_off"

        results = await asyncio.gather(*(one(c) for c in competitors))
        if any(err == "tm_off" for _, _, err in results):
            yield step("past", "warn", "Time Machine isn't enabled on this Keenable account: reading point-in-time search instead")
        for name, versions, err in results:
            if err == "tm_off":
                partial.add(name)
            if err and err != "tm_off":
                yield step("past", "warn", f"{name}: {err}")
            histories[name] = versions
            yield {"type": "history", "company": name, "versions": [v.__dict__ for v in versions]}
        yield step("past", "done", f"{sum(len(v) for v in histories.values())} snapshots read")

        live_tiers: dict[str, dict[str, float]] = {}
        try:
            pages = await kn.fetch([c["url"] for c in competitors], max_age_hours=0, max_chars=12000)
        except KeenableError:
            pages = []
        by_url = {p["url"].rstrip("/"): p for p in pages}
        for comp in competitors:
            page = by_url.get(comp["url"].rstrip("/"))
            if not page or not page["content"]:
                continue
            live_tiers[comp["name"]] = await read_tiers(page["content"], comp["name"])
        keenable_usage = dict(kn.usage)

    revenue, sales_demo, creem_usage = {}, True, {}
    if settings.creem_live:
        try:
            async with Creem(settings) as creem:
                revenue = daily_revenue(await creem.transactions(product_id=settings.creem_product_id or None))
                creem_usage = dict(creem.usage)
                sales_demo = False
        except CreemError:
            revenue = {}
    if not revenue:
        revenue, sales_demo = demo.revenue(), True

    usage = {"keenable": keenable_usage, "creem": creem_usage, "claude": claude_calls, "demo": False}
    async for event in _assemble(settings, brief, run_id, started, histories, live_tiers, revenue,
                                 sales_demo, usage, 0.0, claude, partial):
        yield event


async def _assemble(settings: Settings, brief: dict[str, Any], run_id: str, started: float,
                    histories: dict[str, list[Version]], live_tiers: dict[str, dict[str, float]],
                    revenue: dict[str, float], sales_demo: bool, usage: dict[str, Any], pause: float,
                    claude=None, partial: set[str] | None = None) -> AsyncIterator[dict[str, Any]]:
    yield step("list", "start", "Writing the naughty-or-nice list")
    await asyncio.sleep(pause)
    changes = []
    for name, versions in histories.items():
        changes.extend(detect_changes(name, versions, start_id=len(changes) + 1,
                                      partial=name in (partial or set())))
    nice = sum(c.verdict == "nice" for c in changes)
    naughty = sum(c.verdict == "naughty" for c in changes)
    yield {"type": "precedents", "items": [c.to_dict() for c in changes]}
    yield step("list", "done", f"{len(changes)} moves: {nice} nice, {naughty} naughty")

    yield step("twice", "start", "Checking it twice against the live pages")
    await asyncio.sleep(pause)
    caught = []
    for c in changes:
        before = c.verdict
        apply_audit(c, live_tiers.get(c.company))
        if before != c.verdict:
            caught.append(c.id)
    yield {"type": "audit", "items": [{"id": c.id, "audit": c.audit, "verdict": c.verdict} for c in changes], "caught": caught}
    yield step("twice", "done", f"{len(caught)} verdict{'s' if len(caught) != 1 else ''} corrected" if caught else "every verdict confirmed")

    yield step("sales", "start", "Reading your sales in CREEM")
    await asyncio.sleep(pause)
    for c in changes:
        c.revenue_effect_pct = revenue_effect(revenue, c.date)
    book = playbook(changes)
    yield {"type": "sales", "revenue": revenue, "demo": sales_demo,
           "effects": {c.id: c.revenue_effect_pct for c in changes}}
    yield {"type": "playbook", "rows": book}
    yield step("sales", "done", "demo sales" if sales_demo else f"{len(revenue)} days of sales")

    yield step("gift", "start", "The committee is choosing a gift")
    await asyncio.sleep(pause)
    items = [c.to_dict() for c in changes]
    committee = None
    claude = claude if claude is not None else (_claude(settings) if not usage.get("demo") else None)
    if claude is not None:
        committee = await claude_committee(claude, settings.claude_model, brief, items, book)
        usage["claude"] = usage.get("claude", 0) + 1
    by = "claude" if committee is not None else "rules"
    committee = committee or rule_committee(brief, items, book)
    yield {"type": "committee", **committee.model_dump(), "by": by}
    yield step("gift", "done", committee.gift.title)

    usage["seconds"] = round(time.monotonic() - started, 1)
    usage["snapshots"] = sum(len(v) for v in histories.values())
    usage["precedents"] = len(changes)
    usage["caught"] = len(caught)
    yield {"type": "usage", **usage}
    yield {"type": "done", "run_id": run_id}


async def _find_competitors(kn: Keenable, brief: dict[str, Any], limit: int) -> list[dict[str, str]]:
    named = [c.strip() for c in brief.get("competitors", []) if c.strip()]
    out: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(url: str, name: str | None = None) -> None:
        host = urlparse(url).netloc.removeprefix("www.")
        if not host or host in seen:
            return
        seen.add(host)
        path = url if "pricing" in url else f"https://{host}/pricing"
        out.append({"name": name or host.split(".")[0].title(), "url": path})

    for name in named:
        if name.startswith("http"):
            add(name)
            continue
        results = await kn.search(f"official pricing page of {name}", max_results=3)
        if results:
            add(results[0]["url"], name)
    if len(out) < limit:
        query = (f"pricing page of a {brief.get('niche', 'software')} product that competes with "
                 f"{brief.get('product', 'a startup')}: plans and monthly prices")
        for r in await kn.search(query, max_results=15):
            if len(out) >= limit:
                break
            add(r["url"])
    return out[:limit]


def _spread(items: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    items = sorted(items, key=lambda v: v["snapshot_at"])
    if len(items) <= n:
        return items
    step_size = (len(items) - 1) / (n - 1)
    return [items[round(i * step_size)] for i in range(n)]

"""HTTP API.

POST /api/profile     the founder's URL -> profile and competitors (no questionnaire)
POST /api/run         the analysis, streamed as server-sent events
GET  /api/replay/{id} a recorded live run, replayed with its original pacing
POST /api/act         start a recommendation in the founder's CREEM store
POST /api/watch       keep watching with Keenable Monitors: Precedent's paid plan, sold through CREEM
GET  /api/actions/{id} the founder's own moves, started in CREEM, and how they're doing
POST /api/competitor  a competitor the founder typed -> its real website, found with Keenable"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
from pathlib import Path
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, store
from .config import Settings, get_settings
from .creem import Creem, CreemError, verify_signature
from .evidence import Ledger
from .keenable import Keenable, KeenableError
from .llm import make_claude
from .pipeline import NotFound, NotReady, prepare, run
from .profile import find_company, host_of

app = FastAPI(title="Precedent")
app.add_middleware(CORSMiddleware, allow_origins=list({"http://localhost:5173", "http://127.0.0.1:5173",
                                                        get_settings().public_url}),
                   allow_methods=["GET", "POST"], allow_headers=["*"])

log = logging.getLogger("precedent")
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _subscriber(x_precedent_subscriber: Annotated[str | None, Header()] = None) -> str:
    """Each browser keeps a random subscriber id. Watch is paid per subscriber, so a paid
    report doesn't open for a different browser (or a private window) that views it."""
    if not x_precedent_subscriber or not store.SUBSCRIBER_ID.match(x_precedent_subscriber):
        raise HTTPException(400, "Your browser didn't say who you are. Reload the page and try again.")
    return x_precedent_subscriber


SubscriberDep = Annotated[str, Depends(_subscriber)]
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


class ProfileRequest(BaseModel):
    url: str = Field(min_length=4, max_length=300)


class Competitor(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=4, max_length=300)
    why: str = ""
    evidence: list[str] = Field(default_factory=list)


class RunRequest(BaseModel):
    draft_id: str
    competitors: list[Competitor] = Field(min_length=1, max_length=6)
    question: str = Field(default="", max_length=300)
    as_of: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ActRequest(BaseModel):
    run_id: str
    index: int = Field(ge=0, le=5)


class WatchRequest(BaseModel):
    run_id: str


class CompetitorRequest(BaseModel):
    draft_id: str
    query: str = Field(min_length=2, max_length=120)


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def plain(exc: KeenableError) -> str:
    """What the founder sees when Keenable fails: never a status code or a raw response."""
    log.warning("Keenable failed: %s", exc)
    if exc.status in (401, 403):
        return "Reading the web isn't switched on here right now. Watch a recorded run instead."
    if exc.status == 429:
        return "We're reading a lot of the web right now. Wait a minute and try again."
    if exc.status in (400, 404, 422):
        return "We couldn't open that address. Check it's typed like yourcompany.com and try again."
    return "We couldn't reach the web just now. Please try again in a minute."


def plain_creem(exc: Exception) -> str:
    log.warning("CREEM failed: %s", exc)
    return "CREEM didn't answer as expected just now. Please try again in a minute."


@app.get("/api/health")
async def health(settings: SettingsDep) -> dict[str, Any]:
    return {"keenable": settings.keenable_live, "creem": settings.creem_live,
            "creem_mode": "sandbox" if "test-api" in settings.creem_base_url else "live",
            "claude": settings.claude_live, "live": settings.keenable_live and settings.claude_live,
            "recordings": store.recordings()}


@app.post("/api/profile")
async def profile(req: ProfileRequest, settings: SettingsDep) -> dict[str, Any]:
    try:
        draft = await prepare(settings, req.url)
    except NotReady as exc:
        raise HTTPException(409, str(exc)) from exc
    except NotFound as exc:
        raise HTTPException(422, str(exc)) from exc
    except KeenableError as exc:
        raise HTTPException(502, plain(exc)) from exc
    await store.save(settings.data_dir, "drafts", draft["draft_id"], draft)
    return draft


@app.post("/api/competitor")
async def add_competitor(req: CompetitorRequest, settings: SettingsDep) -> dict[str, Any]:
    """Find the website of a competitor the founder typed. A name is searched, never turned into name.com."""
    draft = store.load(settings.data_dir, "drafts", req.draft_id)
    if not draft:
        raise HTTPException(404, "Read the site first: no such draft")
    if not settings.keenable_live:
        raise HTTPException(409, "Looking up competitors isn't switched on here")
    ledger = Ledger(draft.get("evidence"))
    try:
        async with Keenable(settings, session_id=req.draft_id) as kn:
            found = await find_company(kn, make_claude(settings), req.query, draft["profile"], ledger)
    except KeenableError as exc:
        raise HTTPException(502, plain(exc)) from exc
    if not found:
        query = req.query.strip()
        if "." in query and " " not in query:
            message = f"We couldn't open {query}. Check the address is right and the site is online."
        else:
            message = f"We couldn't find a website for {query}. Check the spelling, or paste its address instead."
        raise HTTPException(404, message)
    draft["evidence"] = ledger.to_list()
    await store.save(settings.data_dir, "drafts", req.draft_id, draft)
    return found


@app.post("/api/run")
async def start_run(req: RunRequest, settings: SettingsDep) -> StreamingResponse:
    draft = store.load(settings.data_dir, "drafts", req.draft_id)
    if not draft:
        raise HTTPException(404, "Read the site first: no such draft")

    async def stream():
        events: list[dict[str, Any]] = []
        run_id = ""
        try:
            async for event in run(settings, draft, [c.model_dump() for c in req.competitors], req.question, req.as_of):
                event["t"] = round(asyncio.get_running_loop().time(), 2)
                events.append(event)
                run_id = event.get("run_id", run_id)
                if event.get("type") == "start":
                    # Saved as soon as it has an id, so Watch and actions find the run while it's
                    # still going, and a browser that leaves mid-run still leaves a report behind
                    await store.save(settings.data_dir, "runs", run_id, {"run_id": run_id, "events": events})
                yield _sse(event)
        except Exception:  # noqa: BLE001 - log it here, tell the founder plainly
            log.exception("run failed")
            error = {"type": "error", "message": "Something went wrong while reading your market. Please try again."}
            events.append(error)
            yield _sse(error)
        finally:
            if run_id:
                store.save_now(settings.data_dir, "runs", run_id, {"run_id": run_id, "events": events})

    return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)


@app.get("/api/replay/{run_id}")
async def replay(run_id: str, settings: SettingsDep, speed: float = 6.0) -> StreamingResponse:
    """Replay a recorded live run. Its real timing is kept, sped up `speed` times."""
    data = store.load_run(settings.data_dir, run_id)
    if not data:
        raise HTTPException(404, "No such run")

    async def stream():
        last = None
        for event in data["events"]:
            t = event.get("t")
            if last is not None and t is not None:
                await asyncio.sleep(min(max((t - last) / max(speed, 0.5), 0.15), 2.5))
            last = t if t is not None else last
            yield _sse({**event, "replay": True})

    return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    data = store.load_run(settings.data_dir, run_id)
    if not data:
        raise HTTPException(404, "No such run")
    return data


def _event(data: dict[str, Any], kind: str) -> dict[str, Any] | None:
    return next((e for e in data["events"] if e.get("type") == kind), None)


WATCH_PRODUCT = {"name": "Precedent Watch", "price_cents": 1900, "currency": "EUR"}


async def _watch_product(settings: Settings, creem: Creem) -> str:
    """Precedent's own product in CREEM: the Watch subscription. Found by name or created once."""
    if settings.creem_watch_product_id:
        return settings.creem_watch_product_id
    meta = store.load_meta(settings.data_dir)
    if meta.get("watch_product_id"):
        return meta["watch_product_id"]
    product = next((p for p in await creem.products() if p.get("name") == WATCH_PRODUCT["name"]), None)
    if product is None:
        product = await creem.create_product(
            name=WATCH_PRODUCT["name"], price_cents=WATCH_PRODUCT["price_cents"], currency=WATCH_PRODUCT["currency"],
            description="Daily Keenable monitors on your competitors' pricing pages and news, with a briefing "
                        "of what changed and what it means for you.", billing_period="every-month")
    await store.save_meta(settings.data_dir, {**meta, "watch_product_id": product["id"]})
    return product["id"]


async def _founder_product(settings: Settings, creem: Creem) -> str:
    """The founder's own product: CREEM_PRODUCT_ID, else the first plan in their store that isn't ours."""
    if settings.creem_product_id:
        return settings.creem_product_id
    ours = store.load_meta(settings.data_dir).get("watch_product_id")
    plan = next((p for p in await creem.products() if p.get("id") != ours and p.get("name") != WATCH_PRODUCT["name"]), None)
    if plan is None:
        raise HTTPException(409, "A discount needs a plan to apply to, and your CREEM store has none yet: add your plan in CREEM first")
    return plan["id"]


def _back_url(settings: Settings, run_id: str, kind: str) -> str:
    """Where CREEM sends the buyer after paying. CREEM adds checkout_id and the rest to it."""
    return f"{settings.public_url}/?run={run_id}&paid={kind}"


async def _store_action(settings: Settings, run_id: str, tag: str, action: dict[str, Any]) -> dict[str, Any]:
    """Start a recommendation in the founder's CREEM store: a discount, an annual plan or a new tier,
    with a checkout for it. It's saved as the founder's own move, so its results can be tracked."""
    if not settings.creem_live:
        raise HTTPException(409, "CREEM isn't connected here, so this can't start in a store")
    kind = action["type"]
    code = f"PRECEDENT{secrets.token_hex(3).upper()}"
    data = store.load_run(settings.data_dir, run_id)
    start = _event(data, "start") if data else None
    currency = ((start or {}).get("profile") or {}).get("currency") or "EUR"
    try:
        async with Creem(settings) as creem:
            product_id, discount_code, discount_id = "", None, None
            if kind == "discount":  # a discount applies to the plan the founder already sells
                product_id = await _founder_product(settings, creem)
                discount = await creem.create_discount(name=action["title"][:60], code=code,
                                                       percentage=max(5, min(int(action.get("discount_percent") or 15), 50)),
                                                       product_ids=[product_id])
                discount_code, discount_id = code, discount.get("id")
            else:
                price = float(action.get("monthly_price") or 10)
                product = await creem.create_product(
                    name=action["title"][:60], description=action["why"][:500], currency=currency.upper()[:3],
                    price_cents=int(round(price * (10 if kind == "annual_plan" else 1) * 100)),
                    billing_period="every-year" if kind == "annual_plan" else "every-month")
                product_id = product["id"]
            checkout = await creem.create_checkout(product_id=product_id, discount_code=discount_code,
                                                   request_id=f"{run_id}-{tag}-{secrets.token_hex(2)}",
                                                   metadata={"claus_run": run_id, "kind": kind},
                                                   success_url=_back_url(settings, run_id, kind))
    except CreemError as exc:
        raise HTTPException(502, plain_creem(exc)) from exc
    mine = store.load(settings.data_dir, "actions", run_id) or {"run_id": run_id, "items": []}
    item = {"id": f"Y{len(mine['items']) + 1}", "tag": tag, "kind": kind, "title": action["title"],
            "code": discount_code, "discount_id": discount_id, "product_id": product_id,
            "checkout_id": checkout.get("id"), "checkout_url": checkout.get("checkout_url"),
            "created": date.today().isoformat()}
    mine["items"].append(item)
    await store.save(settings.data_dir, "actions", run_id, mine)
    return {"action": kind, **item}


@app.post("/api/act")
async def act(req: ActRequest, settings: SettingsDep) -> dict[str, Any]:
    """Start one of the report's recommendations in the founder's CREEM store."""
    data = store.load_run(settings.data_dir, req.run_id)
    analysis = _event(data, "analysis") if data else None
    if not analysis or req.index >= len(analysis["recommendations"]):
        raise HTTPException(404, "No such recommendation")
    rec = analysis["recommendations"][req.index]
    if rec["action"] not in ("discount", "annual_plan", "new_tier"):
        raise HTTPException(409, "This recommendation doesn't start in the store")
    return await _store_action(settings, req.run_id, f"rec{req.index}",
                               {"type": rec["action"], "title": rec["title"], "why": rec["why"],
                                "discount_percent": rec.get("discount_percent"), "monthly_price": rec.get("monthly_price")})


def _day_of(created: Any) -> str:
    """CREEM timestamps arrive as epoch milliseconds or ISO strings."""
    if isinstance(created, (int, float)):
        return datetime.fromtimestamp(created / (1000 if created > 1e11 else 1)).date().isoformat()
    return str(created or "")[:10]


@app.get("/api/actions/{run_id}")
async def my_moves(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    """The founder's own moves, started from this report, with how each is doing in CREEM:
    was the checkout paid, how often the discount was redeemed, what the new plan sold."""
    mine = store.load(settings.data_dir, "actions", run_id)
    if not mine or not settings.creem_live:
        return {"items": []}
    out = []
    async with Creem(settings) as creem:
        for item in mine["items"]:
            row = {**item, "paid": False, "redeemed": None, "orders": 0, "revenue": 0.0}
            try:
                if item.get("checkout_id"):
                    row["paid"] = (await creem.checkout(item["checkout_id"])).get("status") == "completed"
                if item.get("discount_id"):
                    row["redeemed"] = (await creem.discount(item["discount_id"])).get("redeem_count", 0)
                paid = [t for t in await creem.transactions(product_id=item["product_id"], pages=2)
                        if t.get("status") in (None, "paid", "succeeded", "completed")
                        and _day_of(t.get("created_at")) >= item["created"]
                        and (item["kind"] != "discount" or t.get("discount_amount"))]
                row["orders"] = len(paid)
                row["revenue"] = round(sum(float(t.get("amount_paid") or t.get("amount") or 0) for t in paid) / 100, 2)
            except CreemError:
                pass
            out.append(row)
    return {"items": out}


async def _start_watch(settings: Settings, run_id: str, sub: str) -> dict[str, Any]:
    """One Keenable page monitor per competitor pricing page and one search monitor per
    competitor's news. Adds only what's missing."""
    data = store.load_run(settings.data_dir, run_id)
    start = _event(data, "start") if data else None
    if not start:
        raise HTTPException(404, "No such run")
    watch_data = _watch_data(settings, run_id, sub)
    watched = {m["company"] for m in watch_data["monitors"]}
    wanted = [c for c in start["competitors"] if c["name"] not in watched]
    try:
        async with Keenable(settings) as kn:
            for comp in wanted:
                host = host_of(comp["url"])
                page = await kn.create_monitor({
                    "name": f"{comp['name']} pricing", "type": "page",
                    "page": {"url": f"https://{host}/pricing", "watch_for": "price changes and new or removed plans"},
                    "schedule": {"type": "interval", "value": "1d"}, "metadata": {"claus_run": run_id, "subscriber": sub}})
                news = await kn.create_monitor({
                    "name": f"{comp['name']} moves", "type": "search",
                    "search": {"query": f"{comp['name']} launches, pricing changes, funding, hiring or layoffs",
                               "max_results": 10},
                    "schedule": {"type": "interval", "value": "1d"}, "metadata": {"claus_run": run_id, "subscriber": sub}})
                watch_data["monitors"] += [
                    {"id": page["id"], "kind": "page", "company": comp["name"], "url": f"https://{host}/pricing"},
                    {"id": news["id"], "kind": "search", "company": comp["name"]}]
    except KeenableError as exc:
        raise HTTPException(502, plain(exc)) from exc
    await store.save(settings.data_dir, "watches", f"{run_id}.{sub}", watch_data)
    return watch_data


def _watch_data(settings: Settings, run_id: str, sub: str) -> dict[str, Any]:
    return store.load(settings.data_dir, "watches", f"{run_id}.{sub}") or {"run_id": run_id, "monitors": []}


def _account(settings: Settings, sub: str) -> dict[str, Any]:
    """The subscriber's Watch plan: paid once through CREEM, it covers every report they watch."""
    return store.load(settings.data_dir, "subscribers", sub) or {"paid": False}


def _price() -> str:
    return f"€{WATCH_PRODUCT['price_cents'] / 100:g}/month"


@app.post("/api/watch")
async def watch(req: WatchRequest, settings: SettingsDep, sub: SubscriberDep) -> dict[str, Any]:
    """Watch is Precedent's paid plan. Without a paid CREEM checkout it returns one to pay;
    once paid, the monitors start. Without CREEM configured (local dev) it starts free."""
    if not settings.keenable_live:
        raise HTTPException(409, "Watching isn't switched on here: this copy runs recorded reports only")
    if _account(settings, sub).get("paid") or not settings.creem_live:
        return {"started": True, **(await _start_watch(settings, req.run_id, sub))}
    if not store.load_run(settings.data_dir, req.run_id):
        raise HTTPException(404, "No such run")
    try:
        async with Creem(settings) as creem:
            checkout = await creem.create_checkout(
                product_id=await _watch_product(settings, creem), request_id=f"{req.run_id}-watch-{secrets.token_hex(2)}",
                metadata={"claus_run": req.run_id, "kind": "watch", "subscriber": sub}, success_url=_back_url(settings, req.run_id, "watch"))
    except CreemError as exc:
        raise HTTPException(502, plain_creem(exc)) from exc
    return {"started": False, "pay_url": checkout.get("checkout_url"), "price": _price()}


class VerifyRequest(BaseModel):
    run_id: str
    checkout_id: str = Field(min_length=3, max_length=80)


@app.post("/api/watch/verify")
async def verify_watch(req: VerifyRequest, settings: SettingsDep, sub: SubscriberDep) -> dict[str, Any]:
    """Back from CREEM: ask CREEM itself whether this checkout was paid (works without a public
    webhook URL), and only then start the monitors."""
    if not settings.creem_live:
        raise HTTPException(409, "CREEM isn't connected here")
    try:
        async with Creem(settings) as creem:
            checkout = await creem.checkout(req.checkout_id)
            watch_product = await _watch_product(settings, creem)
    except CreemError as exc:
        raise HTTPException(502, plain_creem(exc)) from exc
    product = checkout.get("product")
    product_id = product.get("id") if isinstance(product, dict) else product
    if checkout.get("status") != "completed" or product_id != watch_product \
            or (checkout.get("metadata") or {}).get("claus_run") != req.run_id:
        raise HTTPException(402, "CREEM hasn't confirmed this payment")
    if (checkout.get("metadata") or {}).get("subscriber") != sub:
        # Someone else's checkout: a paid link opened in another browser doesn't unlock Watch there
        raise HTTPException(403, "This payment was made in another browser. Open Watch there, or subscribe here.")
    customer, subscription = checkout.get("customer"), checkout.get("subscription")
    await store.save(settings.data_dir, "subscribers", sub, {
        "paid": True, "checkout_id": req.checkout_id,
        "customer_id": customer.get("id") if isinstance(customer, dict) else customer,
        "subscription_id": subscription.get("id") if isinstance(subscription, dict) else subscription})
    return {"started": True, **(await _start_watch(settings, req.run_id, sub))}


@app.get("/api/watch/{run_id}/portal")
async def watch_portal(run_id: str, settings: SettingsDep, sub: SubscriberDep) -> dict[str, Any]:
    """CREEM's customer portal, where the subscriber manages or cancels Watch."""
    account = _account(settings, sub)
    if not account.get("customer_id") or not settings.creem_live:
        raise HTTPException(404, "No subscription in this browser")
    try:
        async with Creem(settings) as creem:
            return {"url": await creem.billing_portal(account["customer_id"])}
    except CreemError as exc:
        raise HTTPException(502, plain_creem(exc)) from exc


async def _feed(settings: Settings, watch_data: dict[str, Any]) -> list[dict[str, Any]]:
    items = []
    async with Keenable(settings) as kn:
        for m in watch_data["monitors"]:
            try:
                for r in (await kn.monitor_feed(m["id"], m["kind"]))[:5]:
                    # A page monitor's first version is the baseline, not a change
                    baseline = m["kind"] == "page" and not r.get("diff") and str(r.get("version")) == "1"
                    items.append({"company": m["company"], "kind": "baseline" if baseline else m["kind"],
                                  "url": r.get("url") or m.get("url"), "title": r.get("title") or "Pricing page",
                                  "summary": r.get("summary") or "", "diff": r.get("diff"),
                                  "when": r.get("matched_at") or r.get("fetched_at") or r.get("created_at")})
            except KeenableError:
                continue
    items.sort(key=lambda i: i.get("when") or "", reverse=True)
    return items


@app.get("/api/watch/{run_id}")
async def watch_feed(run_id: str, settings: SettingsDep, sub: SubscriberDep) -> dict[str, Any]:
    watch_data, account = _watch_data(settings, run_id, sub), _account(settings, sub)
    base = {"paid": bool(account.get("paid")), "price": _price(), "subscribed": bool(account.get("customer_id"))}
    if not watch_data["monitors"]:
        return {**base, "watching": False, "items": []}
    items = await _feed(settings, watch_data)
    return {**base, "watching": True, "monitors": len(watch_data["monitors"]),
            "companies": sorted({m["company"] for m in watch_data["monitors"]}), "items": items}


@app.get("/api/watch/{run_id}/briefing")
async def watch_briefing(run_id: str, settings: SettingsDep, sub: SubscriberDep) -> dict[str, Any]:
    """Claude reads what the monitors found and says what it means for this founder.
    Cached per set of findings, so the briefing is written once per change."""
    watch_data = store.load(settings.data_dir, "watches", f"{run_id}.{sub}")
    data = store.load_run(settings.data_dir, run_id)
    if not watch_data or not data or not watch_data.get("monitors"):
        return {"briefing": None}
    items = await _feed(settings, watch_data)
    key = hashlib.sha256(json.dumps([(i["company"], i["kind"], i["url"], i["when"]) for i in items
                                     if i["kind"] != "baseline"]).encode()).hexdigest()[:16]
    cached = watch_data.get("briefing")
    if cached and cached.get("key") == key:
        return {"briefing": cached["data"]}
    claude = make_claude(settings)
    if claude is None:
        return {"briefing": None}
    result = await agent.brief(claude, data["events"], items)
    briefing = result.model_dump() if result else None
    watch_data["briefing"] = {"key": key, "data": briefing}
    await store.save(settings.data_dir, "watches", f"{run_id}.{sub}", watch_data)
    return {"briefing": briefing}


@app.post("/api/creem/webhook")
async def creem_webhook(request: Request, settings: SettingsDep) -> dict[str, bool]:
    raw = await request.body()
    if not verify_signature(raw, request.headers.get("creem-signature"), settings.creem_webhook_secret):
        raise HTTPException(401, "Bad signature")
    event = json.loads(raw)
    if event.get("eventType") == "checkout.completed":
        obj = event.get("object", {})
        meta = obj.get("metadata") or {}
        run_id = meta.get("claus_run") or ""
        order = obj.get("order") or {}
        if store.RUN_ID.match(run_id):
            await store.bump_sale(settings.data_dir, run_id, float(order.get("amount", 0)) / 100, meta.get("kind", "?"))
    return {"ok": True}


@app.get("/api/sales/{run_id}")
async def sales(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    return store.sale_stats(settings.data_dir, run_id)


# In production one server does it all: the built frontend is served next to the API.
WEB = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")

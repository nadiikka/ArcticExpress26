"""HTTP API.

POST /api/profile     the founder's URL -> profile and competitors (no questionnaire)
POST /api/run         the analysis, streamed as server-sent events
GET  /api/replay/{id} a recorded live run, replayed with its original pacing
POST /api/act         start a recommendation in the founder's CREEM store
POST /api/watch       keep watching with Keenable Monitors, sold as a CREEM subscription"""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import agent, store
from .agent import Action
from .config import Settings, get_settings
from .creem import Creem, CreemError, verify_signature
from .keenable import Keenable, KeenableError
from .llm import make_claude
from .pipeline import NotReady, prepare, run
from .profile import host_of

app = FastAPI(title="Claus")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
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


class Turn(BaseModel):
    role: str = Field(pattern="^(founder|claus)$")
    text: str = Field(max_length=2000)


class AskRequest(BaseModel):
    run_id: str
    message: str = Field(min_length=1, max_length=600)
    history: list[Turn] = Field(default_factory=list, max_length=20)


class DoRequest(BaseModel):
    run_id: str
    action: Action


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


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
    except KeenableError as exc:
        raise HTTPException(502, str(exc)) from exc
    await store.save(settings.data_dir, "drafts", draft["draft_id"], draft)
    return draft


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
                yield _sse(event)
        except Exception as exc:  # noqa: BLE001 - report, never leak a traceback
            error = {"type": "error", "message": f"Claus tripped: {type(exc).__name__}: {str(exc)[:200]}"}
            events.append(error)
            yield _sse(error)
        if run_id:
            await store.save(settings.data_dir, "runs", run_id, {"run_id": run_id, "events": events})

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


async def _store_action(settings: Settings, run_id: str, tag: str, action: dict[str, Any]) -> dict[str, Any]:
    """Create a discount, an annual plan or a new tier in the founder's CREEM store, plus a
    checkout whose metadata carries the run id back in the webhook."""
    if not (settings.creem_live and settings.creem_product_id):
        raise HTTPException(409, "Connect CREEM: set CREEM_API_KEY and CREEM_PRODUCT_ID")
    kind = action["type"]
    code = f"CLAUS{secrets.token_hex(3).upper()}"
    try:
        async with Creem(settings) as creem:
            product_id, discount_code = settings.creem_product_id, None
            if kind == "discount":
                await creem.create_discount(name=action["title"][:60], code=code,
                                            percentage=max(5, min(int(action.get("discount_percent") or 15), 50)),
                                            product_ids=[product_id])
                discount_code = code
            else:
                price = float(action.get("monthly_price") or 10)
                product = await creem.create_product(
                    name=action["title"][:60], description=action["why"][:500],
                    price_cents=int(round(price * (10 if kind == "annual_plan" else 1) * 100)),
                    billing_period="every-year" if kind == "annual_plan" else "every-month")
                product_id = product.get("id", product_id)
            checkout = await creem.create_checkout(product_id=product_id, discount_code=discount_code,
                                                   request_id=f"{run_id}-{tag}",
                                                   metadata={"claus_run": run_id, "kind": kind})
    except CreemError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"action": kind, "code": discount_code, "product_id": product_id, "checkout_url": checkout.get("checkout_url")}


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


async def _start_watch(settings: Settings, run_id: str, companies: list[str] | None = None) -> dict[str, Any]:
    """One Keenable page monitor per competitor pricing page and one search monitor per
    competitor's news, plus a CREEM checkout for the watch subscription. Adds only what's missing."""
    data = store.load_run(settings.data_dir, run_id)
    start = _event(data, "start") if data else None
    if not start:
        raise HTTPException(404, "No such run")
    watch_data = store.load(settings.data_dir, "watches", run_id) or {"run_id": run_id, "monitors": [], "checkout_url": None}
    watched = {m["company"] for m in watch_data["monitors"]}
    wanted = [c for c in start["competitors"] if (not companies or c["name"] in companies) and c["name"] not in watched]
    try:
        async with Keenable(settings) as kn:
            for comp in wanted:
                host = host_of(comp["url"])
                page = await kn.create_monitor({
                    "name": f"{comp['name']} pricing", "type": "page",
                    "page": {"url": f"https://{host}/pricing", "watch_for": "price changes and new or removed plans"},
                    "schedule": {"type": "interval", "value": "1d"}, "metadata": {"claus_run": run_id}})
                news = await kn.create_monitor({
                    "name": f"{comp['name']} moves", "type": "search",
                    "search": {"query": f"{comp['name']} launches, pricing changes, funding, hiring or layoffs",
                               "max_results": 10},
                    "schedule": {"type": "interval", "value": "1d"}, "metadata": {"claus_run": run_id}})
                watch_data["monitors"] += [
                    {"id": page["id"], "kind": "page", "company": comp["name"], "url": f"https://{host}/pricing"},
                    {"id": news["id"], "kind": "search", "company": comp["name"]}]
    except KeenableError as exc:
        raise HTTPException(502, str(exc)) from exc
    product_id = settings.creem_watch_product_id or settings.creem_product_id
    if not watch_data.get("checkout_url") and settings.creem_live and product_id:
        try:
            async with Creem(settings) as creem:
                checkout = await creem.create_checkout(product_id=product_id, request_id=f"{run_id}-watch",
                                                       metadata={"claus_run": run_id, "kind": "watch"})
                watch_data["checkout_url"] = checkout.get("checkout_url")
        except CreemError:
            pass
    await store.save(settings.data_dir, "watches", run_id, watch_data)
    return {**watch_data, "added": [c["name"] for c in wanted]}


@app.post("/api/watch")
async def watch(req: WatchRequest, settings: SettingsDep) -> dict[str, Any]:
    return await _start_watch(settings, req.run_id)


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
async def watch_feed(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    watch_data = store.load(settings.data_dir, "watches", run_id)
    if not watch_data:
        return {"watching": False, "items": []}
    items = await _feed(settings, watch_data)
    return {"watching": True, "monitors": len(watch_data["monitors"]),
            "companies": sorted({m["company"] for m in watch_data["monitors"]}),
            "checkout_url": watch_data.get("checkout_url"), "items": items}


@app.get("/api/watch/{run_id}/briefing")
async def watch_briefing(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    """Claus reads what the monitors found and says what it means for this founder.
    Cached per set of findings, so the briefing is written once per change."""
    watch_data = store.load(settings.data_dir, "watches", run_id)
    data = store.load_run(settings.data_dir, run_id)
    if not watch_data or not data:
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
    await store.save(settings.data_dir, "watches", run_id, watch_data)
    return {"briefing": briefing}


@app.post("/api/ask")
async def ask_claus(req: AskRequest, settings: SettingsDep) -> dict[str, Any]:
    """Ask Claus about the report. He answers from its evidence and may propose an action."""
    data = store.load_run(settings.data_dir, req.run_id)
    if not data:
        raise HTTPException(404, "No such run")
    claude = make_claude(settings)
    if claude is None:
        raise HTTPException(409, "Claus needs ANTHROPIC_API_KEY to talk")
    reply = await agent.ask(claude, data["events"], req.message, [h.model_dump() for h in req.history])
    if reply is None:
        raise HTTPException(502, "Claus couldn't answer that one. Try rephrasing.")
    out = reply.model_dump()
    if out["action"]["type"] in ("discount", "annual_plan", "new_tier") and not settings.creem_live:
        out["action"]["unavailable"] = "CREEM isn't connected"
    return out


@app.post("/api/agent/do")
async def agent_do(req: DoRequest, settings: SettingsDep) -> dict[str, Any]:
    """Run an action Claus proposed. The UI calls this only after the founder confirms it."""
    action = req.action.model_dump()
    if action["type"] == "watch":
        result = await _start_watch(settings, req.run_id, action["companies"] or None)
        return {"type": "watch", "added": result["added"], "monitors": len(result["monitors"]),
                "checkout_url": result.get("checkout_url")}
    if action["type"] in ("discount", "annual_plan", "new_tier"):
        if not store.load_run(settings.data_dir, req.run_id):
            raise HTTPException(404, "No such run")
        return await _store_action(settings, req.run_id, f"ask{secrets.token_hex(2)}", action)
    raise HTTPException(400, "Nothing to do")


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

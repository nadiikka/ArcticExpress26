"""HTTP API.

POST /api/profile     the founder's URL -> profile and competitors (no questionnaire)
POST /api/run         the analysis, streamed as server-sent events
GET  /api/replay/{id} a recorded live run, replayed with its original pacing
POST /api/act         start a recommendation in the founder's CREEM store
POST /api/watch       keep watching with Keenable Monitors, sold as a CREEM subscription"""

from __future__ import annotations

import asyncio
import json
import secrets
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import store
from .config import Settings, get_settings
from .creem import Creem, CreemError, verify_signature
from .keenable import Keenable, KeenableError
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


@app.post("/api/act")
async def act(req: ActRequest, settings: SettingsDep) -> dict[str, Any]:
    """Start a recommendation in the founder's CREEM store: a discount code, an annual plan
    or a new tier, plus a checkout link whose metadata carries the run id back in the webhook."""
    data = store.load_run(settings.data_dir, req.run_id)
    analysis = _event(data, "analysis") if data else None
    if not analysis or req.index >= len(analysis["recommendations"]):
        raise HTTPException(404, "No such recommendation")
    rec = analysis["recommendations"][req.index]
    if rec["action"] not in ("discount", "annual_plan", "new_tier"):
        raise HTTPException(409, "This recommendation doesn't start in the store")
    if not (settings.creem_live and settings.creem_product_id):
        raise HTTPException(409, "Connect CREEM: set CREEM_API_KEY and CREEM_PRODUCT_ID")
    code = f"CLAUS{secrets.token_hex(3).upper()}"
    try:
        async with Creem(settings) as creem:
            product_id, discount_code = settings.creem_product_id, None
            if rec["action"] == "discount":
                await creem.create_discount(name=rec["title"][:60], code=code,
                                            percentage=int(rec.get("discount_percent") or 15), product_ids=[product_id])
                discount_code = code
            else:
                price = float(rec.get("monthly_price") or 10)
                product = await creem.create_product(
                    name=rec["title"][:60], description=rec["why"][:500],
                    price_cents=int(round(price * (10 if rec["action"] == "annual_plan" else 1) * 100)),
                    billing_period="every-year" if rec["action"] == "annual_plan" else "every-month")
                product_id = product.get("id", product_id)
            checkout = await creem.create_checkout(product_id=product_id, discount_code=discount_code,
                                                   request_id=f"{req.run_id}-{req.index}",
                                                   metadata={"claus_run": req.run_id, "kind": rec["action"]})
    except CreemError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"action": rec["action"], "code": discount_code, "product_id": product_id,
            "checkout_url": checkout.get("checkout_url")}


@app.post("/api/watch")
async def watch(req: WatchRequest, settings: SettingsDep) -> dict[str, Any]:
    """Keep watching: one Keenable page monitor per competitor pricing page and one search
    monitor per competitor's news, plus a CREEM checkout for the watch subscription."""
    data = store.load_run(settings.data_dir, req.run_id)
    start = _event(data, "start") if data else None
    if not start:
        raise HTTPException(404, "No such run")
    existing = store.load(settings.data_dir, "watches", req.run_id)
    if existing:
        return existing
    monitors = []
    try:
        async with Keenable(settings) as kn:
            for comp in start["competitors"]:
                host = host_of(comp["url"])
                page = await kn.create_monitor({
                    "name": f"{comp['name']} pricing", "type": "page",
                    "page": {"url": f"https://{host}/pricing", "watch_for": "price changes and new or removed plans"},
                    "schedule": {"type": "interval", "value": "1d"}, "metadata": {"claus_run": req.run_id}})
                news = await kn.create_monitor({
                    "name": f"{comp['name']} moves", "type": "search",
                    "search": {"query": f"{comp['name']} launches, pricing changes, funding, hiring or layoffs",
                               "max_results": 10},
                    "schedule": {"type": "interval", "value": "1d"}, "metadata": {"claus_run": req.run_id}})
                monitors += [{"id": page["id"], "kind": "page", "company": comp["name"], "url": f"https://{host}/pricing"},
                             {"id": news["id"], "kind": "search", "company": comp["name"]}]
    except KeenableError as exc:
        raise HTTPException(502, str(exc)) from exc
    checkout_url = None
    product_id = settings.creem_watch_product_id or settings.creem_product_id
    if settings.creem_live and product_id:
        try:
            async with Creem(settings) as creem:
                checkout = await creem.create_checkout(product_id=product_id, request_id=f"{req.run_id}-watch",
                                                       metadata={"claus_run": req.run_id, "kind": "watch"})
                checkout_url = checkout.get("checkout_url")
        except CreemError:
            checkout_url = None
    payload = {"run_id": req.run_id, "monitors": monitors, "checkout_url": checkout_url}
    await store.save(settings.data_dir, "watches", req.run_id, payload)
    return payload


@app.get("/api/watch/{run_id}")
async def watch_feed(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    watch_data = store.load(settings.data_dir, "watches", run_id)
    if not watch_data:
        return {"watching": False, "items": []}
    items = []
    async with Keenable(settings) as kn:
        for m in watch_data["monitors"]:
            try:
                for r in (await kn.monitor_feed(m["id"], m["kind"]))[:5]:
                    # A page monitor's first version is the baseline, not a change
                    baseline = m["kind"] == "page" and not r.get("diff") and str(r.get("version")) == "1"
                    kind = "baseline" if baseline else m["kind"]
                    items.append({"company": m["company"], "kind": kind,
                                  "url": r.get("url") or m.get("url"),
                                  "title": r.get("title") or "Pricing page",
                                  "summary": r.get("summary") or "", "when": r.get("matched_at") or r.get("fetched_at")
                                  or r.get("created_at")})
            except KeenableError:
                continue
    items.sort(key=lambda i: i.get("when") or "", reverse=True)
    return {"watching": True, "monitors": len(watch_data["monitors"]), "checkout_url": watch_data.get("checkout_url"),
            "items": items}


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

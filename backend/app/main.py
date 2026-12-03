"""HTTP API. The run streams as server-sent events; the gift is wrapped in CREEM."""

from __future__ import annotations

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
from .pipeline import run

app = FastAPI(title="Little Claus")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


class Brief(BaseModel):
    product: str = Field(min_length=2, max_length=200)
    niche: str = Field(min_length=2, max_length=120)
    price: str = Field(default="", max_length=60)
    question: str = Field(default="A competitor changed prices. What should I do?", max_length=300)
    competitors: list[str] = Field(default_factory=list, max_length=8)
    mode: str = Field(default="live", pattern="^(live|demo)$")
    fast: bool = False


class GiftRequest(BaseModel):
    run_id: str


@app.get("/api/health")
async def health(settings: SettingsDep) -> dict[str, Any]:
    return {"keenable": settings.keenable_live, "creem": settings.creem_live,
            "creem_mode": "sandbox" if "test-api" in settings.creem_base_url else "live",
            "claude": settings.claude_live}


@app.post("/api/run")
async def start_run(brief: Brief, settings: SettingsDep) -> StreamingResponse:
    async def stream():
        events: list[dict[str, Any]] = []
        run_id = ""
        try:
            async for event in run(settings, brief.model_dump()):
                events.append(event)
                run_id = event.get("run_id", run_id)
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001 - report, never leak a traceback
            error = {"type": "error", "message": f"Claus tripped: {type(exc).__name__}"}
            events.append(error)
            yield f"data: {json.dumps(error)}\n\n"
        if run_id:
            await store.save_run(settings.data_dir, run_id, {"run_id": run_id, "events": events})

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    data = store.load_run(settings.data_dir, run_id)
    if not data:
        raise HTTPException(404, "No such run")
    return data


@app.post("/api/gift/wrap")
async def wrap_gift(req: GiftRequest, settings: SettingsDep) -> dict[str, Any]:
    """Turn the committee's gift into something real in CREEM: a discount code or a new
    product, plus a checkout link that carries the run id back in the webhook."""
    data = store.load_run(settings.data_dir, req.run_id)
    if not data:
        raise HTTPException(404, "No such run")
    committee = next((e for e in data["events"] if e.get("type") == "committee"), None)
    if not committee:
        raise HTTPException(409, "This run has no gift yet")
    gift = committee["gift"]
    code = f"CLAUS-{secrets.token_hex(2).upper()}"
    if not (settings.creem_live and settings.creem_product_id):
        return {"demo": True, "code": code, "checkout_url": None, "kind": gift["kind"],
                "note": "Set CREEM_API_KEY and CREEM_PRODUCT_ID to wrap gifts in your CREEM sandbox."}
    try:
        async with Creem(settings) as creem:
            product_id = settings.creem_product_id
            discount_code = None
            if gift["kind"] == "discount":
                await creem.create_discount(name=gift["title"][:60], code=code,
                                            percentage=int(gift.get("discount_percent") or 15), product_ids=[product_id])
                discount_code = code
            elif gift["kind"] in ("annual_plan", "new_tier"):
                price = float(gift.get("monthly_price") or 10)
                product = await creem.create_product(
                    name=gift["title"][:60], description=gift["rationale"][:500],
                    price_cents=int(round(price * (10 if gift["kind"] == "annual_plan" else 1) * 100)),
                    billing_period="every-year" if gift["kind"] == "annual_plan" else "every-month")
                product_id = product.get("id", product_id)
            checkout = await creem.create_checkout(product_id=product_id, discount_code=discount_code,
                                                   request_id=req.run_id, metadata={"claus_run": req.run_id})
    except CreemError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"demo": False, "code": discount_code, "product_id": product_id, "kind": gift["kind"],
            "checkout_url": checkout.get("checkout_url")}


@app.post("/api/creem/webhook")
async def creem_webhook(request: Request, settings: SettingsDep) -> dict[str, bool]:
    raw = await request.body()
    if not verify_signature(raw, request.headers.get("creem-signature"), settings.creem_webhook_secret):
        raise HTTPException(401, "Bad signature")
    event = json.loads(raw)
    if event.get("eventType") == "checkout.completed":
        obj = event.get("object", {})
        run_id = (obj.get("metadata") or {}).get("claus_run") or obj.get("request_id") or ""
        order = obj.get("order") or {}
        if store.RUN_ID.match(run_id):
            await store.bump_gift(settings.data_dir, run_id, float(order.get("amount", 0)) / 100, demo=False)
    return {"ok": True}


@app.post("/api/gift/demo-open")
async def demo_open(req: GiftRequest, settings: SettingsDep) -> dict[str, Any]:
    """Demo mode only: pretend a customer opened the gift, as a webhook would."""
    if settings.creem_live and settings.creem_product_id:
        raise HTTPException(409, "CREEM is connected: open the real checkout instead")
    if not store.load_run(settings.data_dir, req.run_id):
        raise HTTPException(404, "No such run")
    return await store.bump_gift(settings.data_dir, req.run_id, 12.0, demo=True)


@app.get("/api/gift/{run_id}")
async def gift_stats(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    return store.gift_stats(settings.data_dir, run_id)

"""CREEM client (test mode by default).

Precedent uses CREEM two ways: as the founder's store (read their plans and sales, start a
recommended discount or plan, track how it does) and as its own till (the Watch subscription).

Docs: https://docs.creem.io (auth header x-api-key, amounts in cents)."""

from __future__ import annotations

import hashlib
import hmac
from collections import Counter
from typing import Any

import httpx

from .config import Settings


class CreemError(RuntimeError):
    pass


def verify_signature(raw_body: bytes, signature: str | None, secret: str) -> bool:
    """`creem-signature` is the hex HMAC-SHA256 of the raw body, keyed with the webhook secret."""
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


class Creem:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.usage: Counter[str] = Counter()
        self._client = httpx.AsyncClient(
            base_url=settings.creem_base_url,
            timeout=settings.timeout_seconds,
            headers={"x-api-key": settings.creem_api_key, "Content-Type": "application/json",
                     "User-Agent": "precedent/1.0"},
        )

    async def __aenter__(self) -> "Creem":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self._client.aclose()

    async def _call(self, method: str, path: str, counter: str, **kwargs: Any) -> dict[str, Any]:
        self.usage[counter] += 1
        response = await self._client.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise CreemError(f"CREEM {method} {path} returned {response.status_code}: {response.text[:300]}")
        return response.json()

    async def transactions(self, *, product_id: str | None = None, pages: int = 5, page_size: int = 50) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for page in range(1, pages + 1):
            params = {"page_number": page, "page_size": page_size}
            if product_id:
                params["product_id"] = product_id
            data = await self._call("GET", "/v1/transactions/search", "transactions", params=params)
            items = data.get("items") or data.get("data") or []
            out.extend(items)
            if len(items) < page_size:
                break
        return out

    async def create_discount(self, *, name: str, code: str, percentage: int,
                              product_ids: list[str], duration: str = "once") -> dict[str, Any]:
        return await self._call("POST", "/v1/discounts", "discounts", json={
            "name": name, "code": code, "type": "percentage", "percentage": percentage,
            "duration": duration, "applies_to_products": product_ids,
        })

    async def create_product(self, *, name: str, description: str, price_cents: int, currency: str = "EUR",
                             billing_type: str = "recurring", billing_period: str = "every-year") -> dict[str, Any]:
        body: dict[str, Any] = {"name": name, "description": description, "price": price_cents,
                                "currency": currency, "billing_type": billing_type}
        if billing_type == "recurring":
            body["billing_period"] = billing_period
        return await self._call("POST", "/v1/products", "products", json=body)

    async def create_checkout(self, *, product_id: str, discount_code: str | None = None, request_id: str | None = None,
                              metadata: dict[str, Any] | None = None, success_url: str | None = None) -> dict[str, Any]:
        body = {"product_id": product_id, "discount_code": discount_code, "request_id": request_id,
                "success_url": success_url or f"{self.settings.public_url}/", "metadata": metadata}
        return await self._call("POST", "/v1/checkouts", "checkouts", json={k: v for k, v in body.items() if v})

    async def checkout(self, checkout_id: str) -> dict[str, Any]:
        return await self._call("GET", "/v1/checkouts", "checkouts_read", params={"checkout_id": checkout_id})

    async def discount(self, discount_id: str) -> dict[str, Any]:
        return await self._call("GET", "/v1/discounts", "discounts_read", params={"discount_id": discount_id})

    async def products(self, *, pages: int = 3, page_size: int = 50) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for page in range(1, pages + 1):
            data = await self._call("GET", "/v1/products/search", "products_read",
                                    params={"page_number": page, "page_size": page_size})
            items = data.get("items") or []
            out.extend(items)
            if len(items) < page_size:
                break
        return out

    async def billing_portal(self, customer_id: str) -> str | None:
        data = await self._call("POST", "/v1/customers/billing", "customers", json={"customer_id": customer_id})
        return data.get("customer_portal_link")

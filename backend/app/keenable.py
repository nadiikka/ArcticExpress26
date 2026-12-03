"""Keenable client: live search, page fetch and Time Machine (point-in-time pages).

Docs: https://docs.keenable.ai (OpenAPI at /api-reference/openapi.json).
Every call is counted so the report can show what it cost and what it read."""

from __future__ import annotations

from collections import Counter
from typing import Any

import httpx

from .config import Settings


class KeenableError(RuntimeError):
    def __init__(self, message: str, status: int = 0, code: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


def pick(obj: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """First present key. Response shapes differ a little between endpoints."""
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) not in (None, ""):
            return obj[key]
    return default


def _rfc3339(when: str) -> str:
    """Time Machine wants a full timestamp with a zone: a bare date becomes midnight UTC."""
    return f"{when}T00:00:00Z" if len(when) == 10 else when


class Keenable:
    def __init__(self, settings: Settings, session_id: str = "") -> None:
        self.settings = settings
        self.session_id = session_id
        self.usage: Counter[str] = Counter()
        self._client = httpx.AsyncClient(
            base_url=settings.keenable_base_url,
            timeout=settings.timeout_seconds,
            headers={"X-API-Key": settings.keenable_api_key, "Content-Type": "application/json"},
        )

    async def __aenter__(self) -> "Keenable":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self._client.aclose()

    async def _post(self, path: str, body: dict[str, Any], counter: str, *, with_session: bool = True) -> dict[str, Any]:
        # POST /v1/fetch rejects session_id; search and Time Machine accept it.
        if self.session_id and with_session:
            body.setdefault("session_id", self.session_id)
        self.usage[counter] += 1
        response = await self._client.post(path, json={k: v for k, v in body.items() if v is not None})
        if response.status_code >= 400:
            try:
                code = response.json().get("code", "")
            except ValueError:
                code = ""
            message = "Time Machine isn't enabled for this Keenable organization" if code == "time_machine_not_enabled" \
                else f"Keenable {path} returned {response.status_code}: {response.text[:300]}"
            raise KeenableError(message, response.status_code, code)
        return response.json()

    async def search(self, query: str, *, max_results: int = 10, site: str | None = None,
                     published_after: str | None = None, published_before: str | None = None,
                     query_time: str | None = None, snippet_max_length: int | None = None,
                     exclude_domains: list[str] | None = None, objective: str | None = None) -> list[dict[str, Any]]:
        """query_time searches the web as it stood at that moment: no newer page is returned."""
        data = await self._post("/v1/search", {
            "query": query, "max_results": max_results, "site": site,
            "published_after": published_after, "published_before": published_before,
            "query_time": query_time, "snippet_max_length": snippet_max_length,
            "exclude_domains": exclude_domains or None, "objective": objective,
        }, "search")
        return [
            {"url": pick(r, "url"), "title": pick(r, "title", default=""),
             "snippet": pick(r, "snippet", "description", default=""),
             "published_at": pick(r, "published_at", "published", "published_date", "date"),
             "acquired_at": pick(r, "acquired_at")}
            for r in data.get("results", []) if pick(r, "url")
        ]

    async def fetch(self, urls: list[str], *, prompt: str | None = None, max_chars: int | None = None,
                    max_age_hours: int | None = None) -> list[dict[str, Any]]:
        """max_age_hours=0 reads the page live: the audit uses that to check today's truth."""
        content = {k: v for k, v in {"prompt": prompt, "max_chars": max_chars}.items() if v is not None}
        retrieval = {"max_age_hours": max_age_hours} if max_age_hours is not None else None
        data = await self._post("/v1/fetch", {"urls": urls, "content": content or None, "retrieval": retrieval}, "fetch",
                                with_session=False)
        return [_page(r) for r in data.get("results", [])]

    async def versions(self, url: str, *, date_from: str, date_to: str, collapse: str = "month",
                       limit: int = 36) -> list[dict[str, Any]]:
        """Time Machine: the archived versions of one page between two dates."""
        data = await self._post("/v1/time-machine/versions", {
            "url": url, "from": _rfc3339(date_from), "to": _rfc3339(date_to), "collapse": collapse, "limit": limit,
        }, "time_machine_versions")
        out = []
        for v in data.get("versions", []):
            when = pick(v, "snapshot_at", "acquired_at", "as_of", "timestamp", "date")
            if when:
                out.append({"snapshot_at": str(when), "raw": v})
        return out

    async def page_as_of(self, url: str, as_of: str, *, max_chars: int = 12000) -> dict[str, Any] | None:
        """Time Machine: the page as it stood at one moment."""
        data = await self._post("/v1/time-machine/fetch", {
            "urls": [url], "as_of": _rfc3339(as_of), "content": {"max_chars": max_chars},
        }, "time_machine_fetch")
        results = data.get("results", [])
        return _page(results[0]) if results else None


    # Monitors: Claus keeps watching after the report (free on Keenable for now).

    async def create_monitor(self, body: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/v1/monitors", body, "monitors_created", with_session=False)

    async def monitor_feed(self, monitor_id: str, kind: str) -> list[dict[str, Any]]:
        """New pages for a search monitor, or captured changes for a page monitor."""
        self.usage["monitor_reads"] += 1
        path = f"/v1/monitors/{monitor_id}/{'versions' if kind == 'page' else 'results'}"
        response = await self._client.get(path)
        if response.status_code >= 400:
            raise KeenableError(f"Keenable {path} returned {response.status_code}", response.status_code)
        data = response.json()
        return data.get("data") or data.get("versions") or data.get("results") or []


def _page(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "url": pick(r, "url", default=""),
        "title": pick(r, "title", default=""),
        "content": pick(r, "content", "markdown", "text", default=""),
        "acquired_at": pick(r, "acquired_at", "snapshot_at", "as_of"),
        "published_at": pick(r, "published_at"),
        "error": pick(r, "error", "error_code"),
    }

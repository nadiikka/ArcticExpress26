"""The evidence ledger. Every page Claus reads gets an id (E1, E2, ...) and keeps its URL,
so every claim in the report can point at the source it came from."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Evidence:
    id: str
    url: str
    title: str
    snippet: str
    published_at: str | None
    company: str  # whose story this is ("" for market-wide pages)
    topic: str  # site, market, product, pricing, funding, team, deals, history, after, live
    source: str  # search, fetch, history (point-in-time search), live (fetched today)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def brief(self, chars: int = 500) -> str:
        date = f" ({self.published_at[:10]})" if self.published_at else ""
        return f"[{self.id}] {self.title}{date} <{self.url}>\n{self.snippet[:chars]}"


class Ledger:
    def __init__(self, items: list[dict[str, Any]] | None = None) -> None:
        self.items: dict[str, Evidence] = {}
        self._keys: dict[tuple[str, str, str], str] = {}
        for item in items or []:
            ev = Evidence(**item)
            self.items[ev.id] = ev
            self._keys[(ev.url, ev.company, ev.topic)] = ev.id

    def add(self, *, url: str, title: str = "", snippet: str = "", published_at: str | None = None,
            company: str = "", topic: str = "", source: str = "search") -> str:
        key = (url, company, topic)
        if key in self._keys:
            return self._keys[key]
        ev_id = f"E{len(self.items) + 1}"
        self.items[ev_id] = Evidence(ev_id, url, (title or url)[:200], (snippet or "").strip()[:2500],
                                     published_at, company, topic, source)
        self._keys[key] = ev_id
        return ev_id

    def get(self, ev_id: str) -> Evidence | None:
        return self.items.get(ev_id)

    def of(self, company: str, topics: set[str] | None = None) -> list[Evidence]:
        return [e for e in self.items.values() if e.company == company and (topics is None or e.topic in topics)]

    def to_list(self) -> list[dict[str, Any]]:
        return [e.to_dict() for e in self.items.values()]

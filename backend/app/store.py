"""Drafts, reports, watches and CREEM counters, kept as JSON files under DATA_DIR."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

_lock = asyncio.Lock()
RUN_ID = re.compile(r"^run-[a-f0-9]{10}$")
DRAFT_ID = re.compile(r"^draft-[a-f0-9]{10}$")
SUBSCRIBER_ID = re.compile(r"^[a-f0-9]{32}$")  # one per browser: Watch is paid per subscriber, not per report
WATCH_ID = re.compile(r"^run-[a-f0-9]{10}\.[a-f0-9]{32}$")  # a report watched by one subscriber
PATTERNS = {"drafts": DRAFT_ID, "subscribers": SUBSCRIBER_ID, "watches": WATCH_ID}
RECORDED = Path(__file__).resolve().parent / "recorded"


def _dir(data_dir: Path, kind: str) -> Path:
    path = data_dir / kind
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save(data_dir: Path, kind: str, item_id: str, payload: dict[str, Any]) -> None:
    async with _lock:
        save_now(data_dir, kind, item_id, payload)


def save_now(data_dir: Path, kind: str, item_id: str, payload: dict[str, Any]) -> None:
    """Write without waiting for the lock: for cleanup that must run even when the task is
    being cancelled (a browser that closed mid-run)."""
    (_dir(data_dir, kind) / f"{item_id}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load(data_dir: Path, kind: str, item_id: str) -> dict[str, Any] | None:
    pattern = PATTERNS.get(kind, RUN_ID)
    if not pattern.match(item_id):
        return None
    path = _dir(data_dir, kind) / f"{item_id}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def load_run(data_dir: Path, run_id: str) -> dict[str, Any] | None:
    return load(data_dir, "runs", run_id) or recorded_run(run_id)


def recorded_run(run_id: str) -> dict[str, Any] | None:
    """Recorded live runs ship with the app, so the demo works with no keys."""
    if not RUN_ID.match(run_id):
        return None
    for path in RECORDED.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("run_id") == run_id:
            return data
    return None


def recordings() -> list[dict[str, Any]]:
    out = []
    for path in sorted(RECORDED.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        start = next((e for e in data["events"] if e["type"] == "start"), {})
        out.append({"name": path.stem, "run_id": data["run_id"], "company": start.get("profile", {}).get("name"),
                    "url": start.get("url"), "as_of": start.get("as_of"), "title": data.get("title", path.stem)})
    return out


async def bump_sale(data_dir: Path, run_id: str, amount: float, kind: str) -> dict[str, Any]:
    async with _lock:
        path = data_dir / "sales.json"
        stats = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        row = stats.setdefault(run_id, {"orders": 0, "revenue": 0.0, "kinds": {}})
        row["orders"] += 1
        row["revenue"] = round(row["revenue"] + amount, 2)
        row["kinds"][kind] = row["kinds"].get(kind, 0) + 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stats), encoding="utf-8")
        return row


def sale_stats(data_dir: Path, run_id: str) -> dict[str, Any]:
    path = data_dir / "sales.json"
    stats = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return stats.get(run_id, {"orders": 0, "revenue": 0.0, "kinds": {}})


def load_meta(data_dir: Path) -> dict[str, Any]:
    """Small app-wide settings learned at runtime, like the Watch product's id in CREEM."""
    path = data_dir / "meta.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


async def save_meta(data_dir: Path, meta: dict[str, Any]) -> None:
    async with _lock:
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def products_made_for_others(data_dir: Path, url: str) -> set[str]:
    """CREEM products Precedent created from reports about a different company than `url`."""
    def host(u: str) -> str:
        return u.split("://")[-1].split("/")[0].removeprefix("www.").lower()
    out: set[str] = set()
    for path in _dir(data_dir, "actions").glob("run-*.json"):
        run = load_run(data_dir, path.stem)
        start = next((e for e in (run or {}).get("events", []) if e.get("type") == "start"), {})
        if start and host(start.get("url", "")) != host(url):
            items = json.loads(path.read_text(encoding="utf-8")).get("items", [])
            out |= {i["product_id"] for i in items if i.get("kind") != "discount" and i.get("product_id")}
    return out

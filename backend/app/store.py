"""Reports and gift counters, kept as JSON files under DATA_DIR."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

_lock = asyncio.Lock()
RUN_ID = re.compile(r"^run-[a-f0-9]{10}$")


def _runs(data_dir: Path) -> Path:
    path = data_dir / "runs"
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save_run(data_dir: Path, run_id: str, payload: dict[str, Any]) -> None:
    async with _lock:
        (_runs(data_dir) / f"{run_id}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load_run(data_dir: Path, run_id: str) -> dict[str, Any] | None:
    if not RUN_ID.match(run_id):
        return None
    path = _runs(data_dir) / f"{run_id}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


async def bump_gift(data_dir: Path, run_id: str, amount: float, demo: bool) -> dict[str, Any]:
    async with _lock:
        path = data_dir / "gifts.json"
        stats = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        row = stats.setdefault(run_id, {"opened": 0, "revenue": 0.0, "demo": demo})
        row["opened"] += 1
        row["revenue"] = round(row["revenue"] + amount, 2)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stats), encoding="utf-8")
        return row


def gift_stats(data_dir: Path, run_id: str) -> dict[str, Any]:
    path = data_dir / "gifts.json"
    stats = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return stats.get(run_id, {"opened": 0, "revenue": 0.0})

"""The naughty-or-nice list. Pure functions, no I/O, so they are easy to test.

A competitor's pricing change is a precedent. We can't see their revenue, but we can see
whether the change *survived*: if a price went up and stayed up for months, the market
accepted it (nice). If it was rolled back, it most likely hurt (naughty)."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

SURVIVAL_DAYS = 60

KINDS = {
    "price_up": "Raised a price",
    "price_down": "Cut a price",
    "tier_added": "Added a tier",
    "tier_removed": "Removed a tier",
    "free_removed": "Removed the free tier",
    "free_added": "Added a free tier",
}


@dataclass
class Version:
    snapshot_at: str  # ISO date of the Time Machine snapshot
    tiers: dict[str, float]  # tier name -> monthly price; 0 = free
    source_url: str = ""

    @property
    def day(self) -> date:
        return _day(self.snapshot_at)


@dataclass
class Change:
    id: str
    company: str
    kind: str
    tier: str
    before: float | None
    after: float | None
    date: str
    before_date: str
    source_url: str
    verdict: str = "too_recent"  # nice | naughty | too_recent
    verdict_reason: str = ""
    audit: str = ""  # filled in by the live check
    revenue_effect_pct: float | None = None  # your CREEM revenue 14 days after vs before
    evidence: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return KINDS.get(self.kind, self.kind)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["label"] = self.label
        return d


def _day(value: str) -> date:
    return datetime.fromisoformat(value.replace("Z", "+00:00")[:25]).date() if "T" in value else date.fromisoformat(value[:10])


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


def detect_changes(company: str, versions: list[Version], start_id: int = 1, partial: bool = False) -> list[Change]:
    """Compare consecutive snapshots and name every tier that appeared, vanished or moved.

    partial=True is for histories read from search snippets: a snippet shows part of a page,
    so a tier missing from it is no evidence the tier was removed. Only price moves on tiers
    seen on both dates count."""
    versions = sorted(versions, key=lambda v: v.day)
    changes: list[Change] = []
    n = start_id
    for prev, cur in zip(versions, versions[1:]):
        before = {_norm(k): (k, v) for k, v in prev.tiers.items()}
        after = {_norm(k): (k, v) for k, v in cur.tiers.items()}
        found: list[tuple[str, str, float | None, float | None]] = []
        for key, (name, price) in after.items():
            if key not in before:
                found.append(("free_added" if price == 0 else "tier_added", name, None, price))
            elif abs(before[key][1] - price) >= 0.5:
                found.append(("price_up" if price > before[key][1] else "price_down", name, before[key][1], price))
        for key, (name, price) in before.items():
            if key not in after:
                found.append(("free_removed" if price == 0 else "tier_removed", name, price, None))
        if partial:
            found = [f for f in found if f[0] in ("price_up", "price_down")]
        for kind, tier, b, a in found:
            # A move that undoes an earlier move is that move's rollback, not a new precedent:
            # judge_survival marks the earlier one naughty.
            earlier = next((c for c in reversed(changes) if _norm(c.tier) == _norm(tier)), None)
            if earlier is not None and earlier.before == a and earlier.after == b:
                continue
            changes.append(Change(
                id=f"P{n}", company=company, kind=kind, tier=tier, before=b, after=a,
                date=cur.day.isoformat(), before_date=prev.day.isoformat(), source_url=cur.source_url or prev.source_url,
            ))
            n += 1
    for change in changes:
        judge_survival(change, versions)
    return changes


def judge_survival(change: Change, versions: list[Version], today: date | None = None) -> None:
    """Nice = the change held for SURVIVAL_DAYS. Naughty = it was rolled back."""
    when = _day(change.date)
    later = [v for v in sorted(versions, key=lambda v: v.day) if v.day > when]
    key = _norm(change.tier)
    for v in later:
        tiers = {_norm(k): p for k, p in v.tiers.items()}
        if change.kind in ("price_up", "price_down") and key in tiers and change.before is not None \
                and abs(tiers[key] - change.before) < 0.5:
            change.verdict, change.verdict_reason = "naughty", f"rolled back to {_money(change.before)} by {v.day.isoformat()}"
            return
        if change.kind in ("tier_removed", "free_removed") and key in tiers:
            change.verdict, change.verdict_reason = "naughty", f"brought back by {v.day.isoformat()}"
            return
        if change.kind in ("tier_added", "free_added") and key not in tiers:
            change.verdict, change.verdict_reason = "naughty", f"dropped again by {v.day.isoformat()}"
            return
    last_seen = later[-1].day if later else when
    held = (last_seen - when).days
    if held >= SURVIVAL_DAYS:
        change.verdict, change.verdict_reason = "nice", f"still in place {held} days later"
    else:
        change.verdict, change.verdict_reason = "too_recent", f"only {held} days of history after it"


def apply_audit(change: Change, live_tiers: dict[str, float] | None) -> None:
    """Checking it twice: compare a 'nice' verdict with today's live page."""
    if live_tiers is None:
        change.audit = "live page unavailable"
        return
    tiers = {_norm(k): p for k, p in live_tiers.items()}
    key = _norm(change.tier)
    if change.kind in ("price_up", "price_down"):
        if key not in tiers:
            change.audit = "tier no longer on the live page"
        elif change.before is not None and abs(tiers[key] - change.before) < 0.5 and change.verdict != "naughty":
            change.verdict, change.audit = "naughty", f"caught twice: live page is back at {_money(change.before)}"
        elif change.after is not None and abs(tiers[key] - change.after) < 0.5:
            change.audit = "confirmed on the live page today"
        else:
            change.audit = f"live page now shows {_money(tiers[key])}"
    elif change.kind in ("tier_removed", "free_removed"):
        if key in tiers and change.verdict != "naughty":
            change.verdict, change.audit = "naughty", "caught twice: the tier is back on the live page"
        else:
            change.audit = "confirmed on the live page today"
    else:
        change.audit = "confirmed on the live page today" if key in tiers else "no longer on the live page"


def wilson(successes: int, total: int, z: float = 1.2816) -> tuple[float, float]:
    """80% Wilson interval: an honest range for 'x of n held', even for small n."""
    if total == 0:
        return 0.0, 1.0
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return max(0.0, centre - margin), min(1.0, centre + margin)


def playbook(changes: list[Change]) -> list[dict[str, Any]]:
    """Per kind of move: how many were tried, how many held, and the range."""
    rows = []
    for kind, label in KINDS.items():
        judged = [c for c in changes if c.kind == kind and c.verdict in ("nice", "naughty")]
        if not judged:
            continue
        nice = sum(c.verdict == "nice" for c in judged)
        low, high = wilson(nice, len(judged))
        effects = [c.revenue_effect_pct for c in judged if c.revenue_effect_pct is not None]
        rows.append({
            "kind": kind, "label": label, "tried": len(judged), "held": nice,
            "rate": round(nice / len(judged), 2), "range": [round(low, 2), round(high, 2)],
            "precedents": [c.id for c in judged],
            "your_revenue_effect_pct": round(sum(effects) / len(effects), 1) if effects else None,
        })
    return sorted(rows, key=lambda r: (-r["rate"], -r["tried"]))


def daily_revenue(transactions: list[dict[str, Any]]) -> dict[str, float]:
    """CREEM transactions -> revenue per day in major units. Amounts arrive in cents."""
    out: dict[str, float] = {}
    for t in transactions:
        created = t.get("created_at")
        amount = t.get("amount_paid", t.get("amount"))
        if created is None or amount is None:
            continue
        if isinstance(created, (int, float)):
            created_day = datetime.fromtimestamp(created / (1000 if created > 1e11 else 1)).date()
        else:
            created_day = _day(str(created))
        out[created_day.isoformat()] = out.get(created_day.isoformat(), 0.0) + float(amount) / 100
    return dict(sorted(out.items()))


def revenue_effect(revenue: dict[str, float], when: str, window: int = 14) -> float | None:
    """Your revenue in the `window` days after a competitor's move, vs the days before, in %."""
    if not revenue:
        return None
    centre = _day(when)
    before = sum(v for d, v in revenue.items() if centre - timedelta(days=window) <= _day(d) < centre)
    after = sum(v for d, v in revenue.items() if centre <= _day(d) < centre + timedelta(days=window))
    if before <= 0:
        return None
    return round((after - before) / before * 100, 1)


def _money(value: float | None) -> str:
    if value is None:
        return "-"
    return "free" if value == 0 else f"{value:g}/mo"

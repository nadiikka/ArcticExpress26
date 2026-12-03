import hashlib
import hmac
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import store
from app.config import Settings, get_settings
from app.creem import verify_signature
from app.main import app


@pytest.fixture
def client(tmp_path):
    settings = replace(Settings(), data_dir=tmp_path, keenable_api_key="", creem_api_key="", creem_product_id="",
                       creem_webhook_secret="whsec_test", use_claude=False)
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_without_keys_reading_a_site_says_what_is_missing(client):
    res = client.post("/api/profile", json={"url": "example.com"})
    assert res.status_code == 409
    assert "isn't switched on" in res.json()["detail"]


def test_a_recorded_run_replays_to_the_end(client):
    recordings = client.get("/api/health").json()["recordings"]
    if not recordings:
        pytest.skip("no recorded runs shipped")
    with client.stream("GET", f"/api/replay/{recordings[0]['run_id']}?speed=1000") as res:
        events = [json.loads(line[6:]) for line in res.iter_lines() if line.startswith("data: ")]
    types = [e["type"] for e in events]
    assert types[0] == "start" and types[-1] == "done"
    assert {"moves", "analysis", "evidence"} <= set(types)
    moves = next(e for e in events if e["type"] == "moves")["items"]
    evidence = {e["id"] for e in next(e for e in events if e["type"] == "evidence")["items"]}
    assert all(set(m["evidence"]) <= evidence for m in moves)  # every move points at real sources


def test_acting_needs_creem(client):
    recordings = store.recordings()
    if not recordings:
        pytest.skip("no recorded runs shipped")
    res = client.post("/api/act", json={"run_id": recordings[0]["run_id"], "index": 0})
    assert res.status_code in (409, 404)


def test_webhook_counts_a_sale_per_run_and_kind(client):
    body = json.dumps({"eventType": "checkout.completed", "object": {
        "metadata": {"claus_run": "run-0123456789", "kind": "watch"}, "order": {"amount": 1900}}}).encode()
    sig = hmac.new(b"whsec_test", body, hashlib.sha256).hexdigest()
    assert client.post("/api/creem/webhook", content=body, headers={"creem-signature": "bad"}).status_code == 401
    assert client.post("/api/creem/webhook", content=body, headers={"creem-signature": sig}).json() == {"ok": True}
    assert client.get("/api/sales/run-0123456789").json() == {"orders": 1, "revenue": 19.0, "kinds": {"watch": 1}}


def test_signature_helper():
    assert verify_signature(b"x", hmac.new(b"k", b"x", hashlib.sha256).hexdigest(), "k")
    assert not verify_signature(b"x", None, "k")


def test_a_competitor_is_looked_up_not_guessed(client):
    # Without a draft (or keys) nothing is invented: no name.com
    res = client.post("/api/competitor", json={"draft_id": "draft-0123456789", "query": "Kova Labs"})
    assert res.status_code == 404


def test_report_context_keeps_only_cited_sources():
    from app.agent import report_context
    events = [{"type": "start", "profile": {"name": "X"}, "competitors": []},
              {"type": "moves", "items": [{"id": "M1", "company": "A", "kind": "launch", "date": "2026-01-01", "title": "t",
                                           "detail": "d", "outcome": "held", "outcome_note": "", "evidence": ["E1"],
                                           "outcome_evidence": [], "check": "ok"}]},
              {"type": "evidence", "items": [{"id": "E1", "title": "a", "url": "u", "snippet": "s", "published_at": None},
                                              {"id": "E2", "title": "b", "url": "v", "snippet": "s", "published_at": None}]}]
    ctx = json.loads(report_context(events))
    assert [s["id"] for s in ctx["sources"]] == ["E1"]


ALICE = {"X-Precedent-Subscriber": "a" * 32}
BOB = {"X-Precedent-Subscriber": "b" * 32}


def test_watch_is_paid_and_checked_with_creem(client):
    # Paying is confirmed by asking CREEM, so without CREEM nothing can be marked paid
    res = client.post("/api/watch/verify", json={"run_id": "run-0123456789", "checkout_id": "ch_123"}, headers=ALICE)
    assert res.status_code == 409
    feed = client.get("/api/watch/run-0123456789", headers=ALICE).json()
    assert feed["watching"] is False and feed["paid"] is False and feed["price"] == "€19/month"


def test_watch_needs_a_subscriber(client):
    assert client.get("/api/watch/run-0123456789").status_code == 400
    assert client.get("/api/watch/run-0123456789", headers={"X-Precedent-Subscriber": "../etc"}).status_code == 400


def test_watch_is_paid_per_browser_not_per_report(client, tmp_path):
    # Alice paid; Bob (another browser or a private window) opens the same report and isn't paid
    import asyncio
    asyncio.run(store.save(tmp_path, "subscribers", "a" * 32, {"paid": True, "customer_id": "cust_1"}))
    asyncio.run(store.save(tmp_path, "watches", f"run-0123456789.{'a' * 32}",
                           {"run_id": "run-0123456789", "monitors": []}))
    assert client.get("/api/watch/run-0123456789", headers=ALICE).json()["paid"] is True
    bob = client.get("/api/watch/run-0123456789", headers=BOB).json()
    assert bob["paid"] is False and bob["subscribed"] is False and bob["watching"] is False


def test_no_moves_tracked_without_a_store(client):
    assert client.get("/api/actions/run-0123456789").json() == {"items": []}


def test_time_machine_dates_carry_a_zone():
    from app.keenable import _rfc3339
    assert _rfc3339("2026-01-20") == "2026-01-20T00:00:00Z"
    assert _rfc3339("2026-01-20T10:00:00Z") == "2026-01-20T10:00:00Z"


def test_a_run_is_saved_from_its_start_so_watch_finds_it_mid_run(client, tmp_path, monkeypatch):
    """Watch and actions need the run while it's still going, and a browser that leaves
    mid-run (to pay, or by closing the tab) must still leave its report behind."""
    import app.main as main
    seen = {}

    async def fake_run(settings, draft, competitors, question, as_of):
        yield {"type": "start", "run_id": "run-0123456789", "competitors": competitors}
        seen["mid_run"] = store.load_run(tmp_path, "run-0123456789")
        raise RuntimeError("boom")

    monkeypatch.setattr(main, "run", fake_run)
    draft_id = "draft-0123456789"
    store.save_now(tmp_path, "drafts", draft_id, {"url": "https://example.com"})
    with client.stream("POST", "/api/run", json={"draft_id": draft_id, "competitors": [{"name": "A", "url": "https://a.com"}]}) as res:
        types = [json.loads(line[6:])["type"] for line in res.iter_lines() if line.startswith("data: ")]
    assert types == ["start", "error"]
    assert seen["mid_run"]["events"][0]["type"] == "start"
    assert [e["type"] for e in store.load_run(tmp_path, "run-0123456789")["events"]] == ["start", "error"]

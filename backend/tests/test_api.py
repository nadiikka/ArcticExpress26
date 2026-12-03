import hashlib
import hmac
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.creem import verify_signature
from app.main import app


@pytest.fixture
def client(tmp_path):
    settings = replace(get_settings(), data_dir=tmp_path, keenable_api_key="", creem_api_key="",
                       creem_webhook_secret="whsec_test", use_claude=False)
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


def events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_demo_run_walks_every_station(client):
    r = client.post("/api/run", json={"product": "Meeting notes AI", "niche": "AI meeting notes", "fast": True})
    assert r.status_code == 200
    evs = events(r)
    done = [e["station"] for e in evs if e["type"] == "step" and e["status"] == "done"]
    assert done == ["chimneys", "past", "list", "twice", "sales", "gift"]
    audit = next(e for e in evs if e["type"] == "audit")
    assert audit["caught"], "the demo shows the audit catching a verdict"
    committee = next(e for e in evs if e["type"] == "committee")
    assert committee["by"] == "rules" and committee["gift"]["kind"] == "discount"
    run_id = evs[-1]["run_id"]
    assert client.get(f"/api/runs/{run_id}").status_code == 200

    wrapped = client.post("/api/gift/wrap", json={"run_id": run_id}).json()
    assert wrapped["demo"] and wrapped["code"].startswith("CLAUS-")
    assert client.post("/api/gift/demo-open", json={"run_id": run_id}).json()["opened"] == 1
    assert client.get(f"/api/gift/{run_id}").json()["opened"] == 1


def test_webhook_needs_a_valid_signature(client):
    body = json.dumps({"eventType": "checkout.completed", "object": {"metadata": {"claus_run": "run-0123456789"},
                                                                     "order": {"amount": 1500}}}).encode()
    assert client.post("/api/creem/webhook", content=body, headers={"creem-signature": "nope"}).status_code == 401
    sig = hmac.new(b"whsec_test", body, hashlib.sha256).hexdigest()
    assert client.post("/api/creem/webhook", content=body, headers={"creem-signature": sig}).status_code == 200
    assert client.get("/api/gift/run-0123456789").json() == {"opened": 1, "revenue": 15.0, "demo": False}


def test_signature_helper():
    assert not verify_signature(b"{}", None, "s")
    assert verify_signature(b"{}", hmac.new(b"s", b"{}", hashlib.sha256).hexdigest(), "s")

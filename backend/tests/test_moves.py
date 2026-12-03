from app.audit import check_citations, check_live, check_recommendations
from app.evidence import Ledger
from app.moves import number_moves, playbook, pricing_moves
from app.precedents import Version

COMP = {"name": "Recapo", "url": "https://recapo.example"}


def history():
    return [Version("2025-01-01", {"Pro": 12}, "https://recapo.example/pricing"),
            Version("2025-04-01", {"Pro": 15}, "https://recapo.example/pricing"),
            Version("2025-10-01", {"Pro": 15}, "https://recapo.example/pricing")]


def test_ledger_gives_one_id_per_source():
    ledger = Ledger()
    a = ledger.add(url="https://x.example/a", title="A", company="Recapo", topic="funding")
    b = ledger.add(url="https://x.example/a", title="A again", company="Recapo", topic="funding")
    assert a == b == "E1"
    assert Ledger(ledger.to_list()).get("E1").title == "A"


def test_a_price_history_becomes_a_move_with_an_outcome():
    ledger = Ledger()
    moves = number_moves(pricing_moves(COMP, history(), ledger, partial=False))
    assert len(moves) == 1
    m = moves[0]
    assert (m["id"], m["kind"], m["before"], m["after"], m["outcome"]) == ("M1", "pricing", 12, 15, "held")
    assert all(ledger.get(e) for e in m["evidence"] + m["outcome_evidence"])


def test_the_live_page_corrects_a_move():
    moves = number_moves(pricing_moves(COMP, history(), Ledger(), partial=False))
    assert check_live(moves, {"Recapo": {"Pro": 12}}) == ["M1"]
    assert moves[0]["outcome"] == "reversed"


def test_a_move_whose_sources_never_name_the_company_is_weak():
    ledger = Ledger()
    good = ledger.add(url="https://news.example/recapo-raises", title="Recapo raises $5M", company="Recapo", topic="funding")
    bad = ledger.add(url="https://news.example/other", title="Another tool launches", company="Recapo", topic="product")
    moves = [{"id": "M1", "company": "Recapo", "source": "news", "evidence": [good]},
             {"id": "M2", "company": "Recapo", "source": "news", "evidence": [bad]}]
    check_citations(moves, ledger)
    assert [m["check_status"] for m in moves] == ["sourced", "weak"]
    recs = [{"precedents": ["M1"]}, {"precedents": ["M1", "M2"]}, {"precedents": ["M9"]}]
    check_recommendations(recs, moves)
    assert [r["check_status"] for r in recs] == ["supported", "partly", "weak"]
    assert recs[2]["precedents"] == []


def test_playbook_counts_only_judged_moves():
    moves = [{"id": "M1", "kind": "launch", "outcome": "grew"}, {"id": "M2", "kind": "launch", "outcome": "stalled"},
             {"id": "M3", "kind": "launch", "outcome": "unclear"}, {"id": "M4", "kind": "funding", "outcome": "too_recent"}]
    rows = playbook(moves)
    assert rows == [{"kind": "launch", "label": "Product launch", "tried": 2, "worked": 1, "rate": 0.5,
                     "range": rows[0]["range"], "moves": ["M1", "M2"], "your_revenue_after": None}]

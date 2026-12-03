from app import demo
from app.extract import heuristic_tiers
from app.precedents import Version, apply_audit, detect_changes, playbook, revenue_effect, wilson


def v(day, **tiers):
    return Version(snapshot_at=day, tiers=tiers, source_url="https://x.example/pricing")


def test_price_rise_that_holds_is_nice():
    versions = [v("2026-01-01", Pro=12), v("2026-02-01", Pro=15), v("2026-06-01", Pro=15)]
    [change] = detect_changes("X", versions)
    assert (change.kind, change.before, change.after) == ("price_up", 12, 15)
    assert change.verdict == "nice"


def test_rolled_back_cut_is_naughty():
    versions = [v("2026-01-01", Pro=20), v("2026-02-01", Pro=14), v("2026-05-01", Pro=20)]
    changes = detect_changes("X", versions)
    cut = next(c for c in changes if c.kind == "price_down")
    assert cut.verdict == "naughty"
    assert "rolled back" in cut.verdict_reason


def test_recent_change_is_not_judged_yet():
    versions = [v("2026-10-01", Pro=10), v("2026-11-01", Pro=13), v("2026-11-20", Pro=13)]
    [change] = detect_changes("X", versions)
    assert change.verdict == "too_recent"


def test_free_tier_removed():
    versions = [v("2026-01-01", Free=0, Plus=9), v("2026-02-01", Plus=9), v("2026-08-01", Plus=9)]
    [change] = detect_changes("X", versions)
    assert change.kind == "free_removed" and change.verdict == "nice"


def test_audit_catches_a_quiet_rollback():
    versions = [v("2026-01-01", Pro=10), v("2026-02-01", Pro=13), v("2026-06-01", Pro=13)]
    [change] = detect_changes("X", versions)
    assert change.verdict == "nice"
    apply_audit(change, {"Pro": 10})
    assert change.verdict == "naughty" and change.audit.startswith("caught twice")


def test_wilson_range_is_honest_for_small_samples():
    low, high = wilson(3, 3)
    assert 0.4 < low < 0.8 and high == 1.0


def test_revenue_effect():
    revenue = {f"2026-03-{d:02d}": 100.0 for d in range(1, 15)} | {f"2026-03-{d:02d}": 120.0 for d in range(15, 29)}
    assert revenue_effect(revenue, "2026-03-15") == 20.0


def test_demo_market_tells_the_story():
    changes = []
    for name, versions in demo.histories().items():
        changes += detect_changes(name, versions, start_id=len(changes) + 1)
    live = demo.live_pages()
    for c in changes:
        apply_audit(c, live[c.company])
    verdicts = {(c.company, c.kind): c.verdict for c in changes}
    assert verdicts[("Recapo", "price_up")] == "nice"
    assert verdicts[("Minutemint", "price_down")] == "naughty"
    assert verdicts[("Scribblebot", "free_removed")] == "nice"
    assert verdicts[("Echonote", "price_up")] == "naughty"  # caught by the audit
    assert playbook(changes)


def test_heuristic_reads_a_simple_pricing_page():
    page = "# Pricing\n\n## Free\nFor trying it out\n\n## Pro\n$15 / month\n\n## Business\n$24 per user/month"
    assert heuristic_tiers(page) == {"Free": 0.0, "Pro": 15.0, "Business": 24.0}


def test_a_rollback_is_not_a_new_move():
    versions = [v("2026-01-01", Pro=20), v("2026-02-01", Pro=14), v("2026-05-01", Pro=20), v("2026-09-01", Pro=20)]
    changes = detect_changes("X", versions)
    assert [(c.kind, c.verdict) for c in changes] == [("price_down", "naughty")]


def test_snippet_histories_count_only_price_moves():
    # A snippet that misses a tier is no evidence the tier was removed.
    versions = [
        Version("2025-01-01", {"Free": 0, "Pro": 10}),
        Version("2025-04-01", {"Pro": 12}),
        Version("2025-09-01", {"Free": 0, "Pro": 12, "Business": 20}),
    ]
    changes = detect_changes("Snippy", versions, partial=True)
    assert [(c.kind, c.tier) for c in changes] == [("price_up", "Pro")]
    assert changes[0].verdict == "nice"

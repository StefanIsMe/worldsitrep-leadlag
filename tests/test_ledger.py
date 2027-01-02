"""Synthetic checks for the ledger statistics: python tests/test_ledger.py"""
import datetime as dt
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ledger  # noqa: E402


def days(n):
    start = dt.date(2026, 1, 1)
    return [(start + dt.timedelta(i)).isoformat() for i in range(n)]


def market_from_moves(ds, moves):
    p, closes = 0.5, {}
    for d, m in zip(ds, moves):
        closes[d] = round(p, 4)
        p = min(0.99, max(0.01, p + m))
    return closes


def test_real_lead_is_found():
    rng = random.Random(1)
    ds = days(120)
    sig = {d: rng.random() * 10 for d in ds}
    # Tomorrow's move is large exactly when today's signal is high.
    moves = [(sig[d] / 100) * rng.choice([-1, 1]) for d in ds]
    t = ledger.run_test(sig, market_from_moves(ds, moves), ds[0])
    assert t["rho"] > 0.5 and t["p"] < 0.05, t


def test_noise_is_not_found():
    rng = random.Random(2)
    ds = days(120)
    sig = {d: rng.random() for d in ds}
    moves = [rng.gauss(0, 0.02) for _ in ds]
    t = ledger.run_test(sig, market_from_moves(ds, moves), ds[0])
    assert t["p"] > 0.05, t


def test_weekday_rhythm_is_not_a_lead():
    rng = random.Random(3)
    ds = days(140)
    wk = {d: dt.date.fromisoformat(d).weekday() < 5 for d in ds}
    sig = {d: (40 if wk[d] else 12) + rng.random() * 3 for d in ds}
    moves = [(0.02 if wk[d] else 0.005) * rng.choice([-1, 1]) * rng.random() for d in ds]
    t = ledger.run_test(sig, market_from_moves(ds, moves), ds[0])
    assert abs(t["rho"]) < 0.3, t


def test_bh_and_verdicts():
    q = ledger.bh([0.01, 0.04, 0.5])
    assert q[0] <= q[1] <= q[2] and abs(q[0] - 0.03) < 1e-9
    assert ledger.verdict({"n": 10}) == "too_early"
    assert ledger.verdict({"n": 40, "p": 0.5, "q": 0.6, "rho": 0.1}) == "no_effect"
    assert ledger.verdict({"n": 40, "p": 0.01, "q": 0.05, "rho": 0.4}) == "holds_up"


def test_keyword_regions():
    regions = ledger.load_regions()
    assert "ukraine_blacksea" in ledger.match_regions("Russia x Ukraine ceasefire", regions)
    assert ledger.match_regions("Will the Fed cut rates?", regions) == ["global"]
    assert "europe" not in ledger.match_regions("Will Trump meet Putin?", regions)


def test_watch_row():
    m = {"title": "Netanyahu out by...?", "question": "Netanyahu out by end of 2026?",
         "token": "1146947", "regions": ["middle_east"], "volume": 10,
         "eventVolume": 125, "endDate": "2026-12-31T00:00:00Z", "closes": {}}
    row = ledger.watch_row("netanyahu-out-before-2027", m)
    assert row == {"slug": "netanyahu-out-before-2027", "title": "Netanyahu out by...?",
                   "question": "Netanyahu out by end of 2026?", "token": "1146947",
                   "regions": ["middle_east"], "volume": 125,
                   "endDate": "2026-12-31T00:00:00Z"}, row
    # No token means nothing to price, so no row.
    assert ledger.watch_row("x", {"title": "t", "question": "q"}) is None
    assert ledger.watch_row("x", {"token": ""}) is None


def test_a_dead_ship_feed_is_not_an_empty_sea():
    """Samples of 30 and 31 December 2026, when the feed shut down for good."""
    import json
    import tempfile
    live = {"at": "2026-12-30T14:14:42Z", "feedAt": "2026-12-30T11:23:02.989Z", "ships": {"europe": 825}}
    dead = {"at": "2026-12-30T21:18:11Z", "feedAt": "2026-12-30T11:23:02.989Z", "ships": {"europe": 0}}
    assert ledger.feed_was_live(live) and not ledger.feed_was_live(dead)
    assert not ledger.feed_was_live({"at": "2026-12-30T21:18:11Z", "feedAt": None})
    old = ledger.SAMPLE_DIR
    with tempfile.TemporaryDirectory() as tmp:
        ledger.SAMPLE_DIR = tmp
        try:
            with open(os.path.join(tmp, "2026-12-29.jsonl"), "w") as fh:
                fh.write("\n".join(json.dumps(r) for r in [live] * 4 + [dead]))
            with open(os.path.join(tmp, "2026-12-31.jsonl"), "w") as fh:
                fh.write("\n".join(json.dumps(dead) for _ in range(4)))
            assert ledger.ship_means("2026-12-29") == {"samples": 4, "mean": {"europe": 825.0}}
            assert ledger.ship_means("2026-12-31") == {}
        finally:
            ledger.SAMPLE_DIR = old
    real = ledger.get_json
    ledger.get_json = lambda *a, **k: {"collectedAt": "2026-12-30T11:23:02.989Z", "vessels": [{"observedAt": "2026-12-30T11:20:00Z", "lat": 50, "lng": 1}]}
    try:
        now = dt.datetime(2027, 1, 2, tzinfo=dt.timezone.utc)
        assert ledger.sample_ships({"europe": {"bbox": [30, 70, -10, 40]}}, now) is None
    finally:
        ledger.get_json = real


def test_best_market_picks_leader_for_exclusive_answers():
    now = ledger.dt.datetime(2026, 12, 17, tzinfo=ledger.dt.timezone.utc)
    ev = {"negRisk": True, "markets": [
        {"question": "Will Richard Grenell lead Venezuela?", "groupItemTitle": "Richard Grenell",
         "clobTokenIds": '["g"]', "volumeNum": 90_000_000, "outcomePrices": '["0.0005","0.9995"]',
         "endDate": "2027-01-01T04:59:00Z"},
        {"question": "Will Maduro lead Venezuela?", "groupItemTitle": "Nicolas Maduro",
         "clobTokenIds": '["m"]', "volumeNum": 6_000_000, "outcomePrices": '["0.85","0.15"]',
         "endDate": "2027-01-01T04:59:00Z"},
        {"question": "Will Person A lead Venezuela?", "groupItemTitle": "Person A",
         "clobTokenIds": '["p"]', "volumeNum": 0, "outcomePrices": '["0.5","0.5"]',
         "endDate": "2027-01-01T04:59:00Z"},
    ]}
    best = ledger.best_market(ev, now)
    assert best["token"] == "m" and best["outcome"] == "Nicolas Maduro", best


def test_best_market_ladder_skips_expired_rungs():
    now = ledger.dt.datetime(2026, 12, 17, tzinfo=ledger.dt.timezone.utc)
    ev = {"markets": [
        {"question": "Ceasefire through December 15?", "clobTokenIds": '["old"]',
         "volumeNum": 50_000_000, "outcomePrices": '["0.97","0.03"]', "endDate": "2026-12-16T00:00:00Z"},
        {"question": "Ceasefire through December 31?", "clobTokenIds": '["new"]',
         "volumeNum": 1_000_000, "outcomePrices": '["0.9","0.1"]', "endDate": "2027-01-01T00:00:00Z"},
    ]}
    assert ledger.best_market(ev, now)["token"] == "new"
    assert ledger.best_market({"markets": [ev["markets"][0]]}, now) is None


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

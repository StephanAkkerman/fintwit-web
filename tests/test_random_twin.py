import random

import numpy as np

from app.services import backtest as bt
from app.services.backtest import BENCHMARK, SellTiming, Signal, exit_study
from app.services.random_twin import compare_days
from tests.test_backtest import make_series


def walk(seed: int, n: int = 750, drift: float = 0.001) -> list[float]:
    rng = np.random.default_rng(seed)
    return list(100 * np.exp(np.cumsum(rng.normal(drift, 0.02, n))))


def market(stocks: int = 40) -> dict:
    series = {f"S{k}": make_series(f"S{k}", walk(k)) for k in range(stocks)}
    return {**series, BENCHMARK: make_series(BENCHMARK, walk(999))}


def test_the_best_days_beat_random_days_and_the_worst_trail_them():
    rng = np.random.default_rng(3)
    outcomes = [rng.normal(0, 5, 60) for _ in range(40)]
    best = compare_days(outcomes, [int(np.argmax(o)) for o in outcomes])
    worst = compare_days(outcomes, [int(np.argmin(o)) for o in outcomes])
    plain = compare_days(outcomes, [int(rng.integers(60)) for _ in outcomes])
    assert best["verdict"] == "better" and best["beats_random"] == 1
    assert worst["verdict"] == "worse" and worst["beats_random"] == 0
    assert plain["verdict"] == "chance"


def test_signals_on_one_stock_count_as_one_cluster():
    # Twenty signals inside one good spell are one lucky pick, not twenty.
    good_spell = np.array([10.0] * 25 + [0.0] * 75)
    result = compare_days([good_spell] * 20, list(range(20)))
    assert result["verdict"] == "chance"


def test_few_signals_get_no_verdict_and_none_get_no_result():
    assert compare_days([np.arange(50.0)] * 3, [1, 2, 3])["verdict"] == "too_few"
    assert compare_days([], []) is None
    # Too close to the end to have later days to compare with.
    assert compare_days([np.arange(50.0)] * 30, [45] * 30) is None


def test_exit_rules_score_about_zero_on_random_prices():
    # Trend rules hold winners longest and sell after falls, which fooled two
    # earlier versions of the test into scores of -2 to -10. One market is
    # noisy, so average several.
    keys = ("rule8_only", "trail15", "hold")
    exits = [v for v in bt.VARIANTS if v.key in keys]
    edges: dict[str, list[float]] = {}
    for first in range(0, 320, 40):
        series = {
            f"S{k}": make_series(f"S{k}", walk(k)) for k in range(first, first + 40)
        }
        series[BENCHMARK] = make_series(BENCHMARK, walk(9000 + first))
        study = exit_study(series, [s for s in series if s != BENCHMARK], exits)
        rows = {r["key"]: r["random_days"] for r in study["rows"]}
        assert rows.pop("hold") is None  # never sells, so has no timing
        for key, row in rows.items():
            edges.setdefault(key, []).append(row["edge_pct"])
        edges.setdefault("placebo", []).append(study["placebo_edge_pct"])
    for key, values in edges.items():
        assert abs(np.mean(values)) < 2, (key, values)


def test_selling_before_the_stock_lags_is_better_than_chance():
    series = market()
    timing = SellTiming(series, [s for s in series if s != BENCHMARK])
    rng = random.Random(1)
    good, bad = [], []
    for symbol in series:
        if symbol == BENCHMARK:
            continue
        days = rng.sample(range(200, 660), 10)
        after = timing._sell_outcomes(symbol)
        good.append((symbol, max(days, key=lambda i: after[i - 200])))
        bad.append((symbol, min(days, key=lambda i: after[i - 200])))
    assert timing.test(good)["verdict"] == "better"
    assert timing.test(bad)["verdict"] == "worse"
    # The same sell reached from several buys is one sell.
    assert timing.test(good * 3)["signals"] == len(good)
    # Too recent to judge.
    assert timing.test([("S1", 740)]) is None


def test_call_timing_finds_an_account_that_buys_before_the_jump():
    series, calls = {}, []
    for k in range(25):
        jump = 330 + k
        s = make_series(f"S{k}", [50.0] * jump + [60.0] * (400 - jump))
        series[s.symbol] = s
        calls.append(Signal(s.symbol, "early", s.days[jump - 3], "bullish"))
        calls.append(Signal(s.symbol, "late", s.days[jump + 2], "bullish"))
        calls.append(Signal(s.symbol, "first", s.days[300], "bullish"))
    timing = bt.CallTiming(calls, series)
    assert timing.test({"early"})["verdict"] == "better"
    assert timing.test({"late"})["verdict"] == "worse"
    assert timing.test({"nobody"}) is None


def test_a_boom_and_bust_shared_by_all_stocks_is_not_timing():
    # Every stock doubles and then halves again, each with its own noise. Early
    # sells look terrible and late ones brilliant unless the group is removed.
    tide = np.concatenate([np.linspace(1, 3, 500), np.linspace(3, 1, 250)])
    series = {
        f"S{k}": make_series(f"S{k}", list(np.array(walk(k, drift=0)) * tide))
        for k in range(40)
    }
    timing = SellTiming(series, series)
    rng = random.Random(2)
    sells = [(symbol, rng.randrange(200, 660)) for symbol in series for _ in range(5)]
    assert timing.test(sells)["verdict"] == "chance"

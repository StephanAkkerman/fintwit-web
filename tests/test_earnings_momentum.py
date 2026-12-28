from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.infra.repos import AdvisorRepo
from app.runtime import earnings_momentum as worker
from app.services import earnings_momentum as em

NOW = datetime(2026, 11, 10, 16, 0, tzinfo=timezone.utc)


def _row(start, end, value, filed):
    return {"start": start, "end": end, "val": value, "filed": filed, "form": "10-Q"}


def _facts(**tags):
    return {
        "facts": {"us-gaap": {t: {"units": {"USD": rows}} for t, rows in tags.items()}}
    }


def test_sales_history_uses_figures_as_first_filed():
    facts = _facts(
        Revenues=[
            _row("2025-01-01", "2025-03-31", 100e6, "2026-05-01"),
            _row("2026-01-01", "2026-03-31", 130e6, "2026-05-01"),
            # A restatement a year later must not rewrite what was known.
            _row("2026-01-01", "2026-03-31", 90e6, "2027-05-01"),
            _row("2027-01-01", "2027-03-31", 180e6, "2027-05-01"),
        ],
        GrossProfit=[
            _row("2025-01-01", "2025-03-31", 40e6, "2026-05-01"),
            _row("2026-01-01", "2026-03-31", 65e6, "2026-05-01"),
        ],
    )
    first, second = em.sales_history(facts)
    assert first["filed"] == date(2026, 5, 1)
    assert first["growth"] == pytest.approx(0.30)
    assert first["margin_gain"] == pytest.approx(0.10)
    assert second["growth"] == pytest.approx(1.0)


def test_sales_history_derives_the_fourth_quarter():
    facts = _facts(
        Revenues=[
            _row("2024-01-01", "2024-09-30", 300e6, "2025-11-01"),
            _row("2025-01-01", "2025-09-30", 330e6, "2025-11-01"),
            _row("2024-01-01", "2024-12-31", 400e6, "2026-02-20"),
            _row("2025-01-01", "2025-12-31", 480e6, "2026-02-20"),
        ]
    )
    [quarter] = em.sales_history(facts)
    assert quarter["end"] == date(2025, 12, 31)
    assert quarter["sales"] == pytest.approx(150e6)
    assert quarter["growth"] == pytest.approx(0.5)


def _history(*growths, margin_gain=0.03, last_filed=date(2026, 11, 5)):
    """Quarters ending Sep 30 and before; the last one filed ``last_filed``."""
    ends = [date(2026, 3, 31), date(2026, 6, 30), date(2026, 9, 30)][-len(growths) :]
    return [
        {
            "end": end,
            "filed": last_filed if end == ends[-1] else end + timedelta(days=35),
            "sales": 50e6,
            "growth": growth,
            "margin_gain": margin_gain,
        }
        for end, growth in zip(ends, growths)
    ]


@pytest.mark.parametrize(
    "history,expected",
    [
        (_history(0.10, 0.12, 0.25), True),
        (_history(0.10, 0.12, 0.19), False),  # not fast enough
        (_history(0.10, 0.22, 0.25), False),  # barely faster than last quarter
        (_history(0.40, 0.12, 0.25), False),  # still below two quarters ago
        (_history(0.10, 0.12, 0.25, margin_gain=0.0), False),
        (_history(0.10, None, 0.25), False),
        (_history(0.12, 0.25), False),  # too little history
    ],
)
def test_is_speeding_up(history, expected):
    assert em.is_speeding_up(history, len(history) - 1) is expected


def test_slowdown_since_ignores_reports_from_before_the_entry():
    history = _history(0.50, 0.30, 0.20)
    assert em.slowdown_since(history, date(2026, 7, 1))["growth"] == 0.30
    assert em.slowdown_since(history, date(2026, 11, 1))["growth"] == 0.20
    assert em.slowdown_since(history, date(2026, 11, 6)) is None


def _bars(change=0.10, volume=4e6, last=date(2026, 11, 6), count=250, after=0):
    """Flat daily bars, then a jump on ``last``, then ``after`` quiet days."""
    days, day = [], last + timedelta(days=after)
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    bars = []
    for day in reversed(days):
        close = 100.0 if day < last else 100.0 * (1 + change)
        bars.append(
            {
                "t": day.isoformat(),
                "close": close,
                "high": close + 1,
                "low": close - 4,
                "volume": volume if day == last else 1e6,
            }
        )
    return bars


# 16:05 in New York on Nov 5: the reaction is the Nov 6 session.
AFTER_CLOSE = datetime(2026, 11, 5, 21, 5, tzinfo=timezone.utc)


def test_earnings_jump_reads_the_session_after_the_release():
    jump = em.earnings_jump(_bars(), AFTER_CLOSE)
    assert jump["date"] == "2026-11-06"
    assert jump["change_pct"] == pytest.approx(10)
    assert jump["volume_ratio"] == pytest.approx(4)
    assert jump["jumped"]
    # Before the open the same day, it is that day's session.
    before_open = datetime(2026, 11, 6, 12, 0, tzinfo=timezone.utc)
    assert em.earnings_jump(_bars(), before_open)["date"] == "2026-11-06"


def test_earnings_jump_needs_size_volume_and_a_strong_close():
    assert not em.earnings_jump(_bars(change=0.07), AFTER_CLOSE)["jumped"]
    assert not em.earnings_jump(_bars(volume=2e6), AFTER_CLOSE)["jumped"]
    faded = _bars()
    faded[-1]["high"] = 130.0
    assert not em.earnings_jump(faded, AFTER_CLOSE)["jumped"]


def test_earnings_jump_waits_for_the_session_to_finish():
    during = datetime(2026, 11, 6, 18, 0, tzinfo=timezone.utc)
    bars = em.finished_bars(_bars(), during)
    assert bars[-1]["t"] == "2026-11-05"
    assert em.earnings_jump(bars, AFTER_CLOSE) is None


def test_find_signal_waits_for_the_report():
    bars = _bars(last=date(2026, 10, 28), after=9)
    jump = em.earnings_jump(bars, datetime(2026, 10, 28, 11, 0, tzinfo=timezone.utc))
    signal = em.find_signal(bars, jump, _history(0.10, 0.12, 0.25))
    assert signal["signal_date"] == "2026-11-05"
    assert signal["previous_growth"] == 0.12
    # Only last quarter's report is out: nothing to confirm the jump yet.
    assert em.find_signal(bars, jump, _history(0.10, 0.12)[:1]) is None


def test_in_stage_4_ignores_the_running_week():
    monday = date(2026, 1, 5)
    weekly = [
        {"t": (monday + timedelta(weeks=i)).isoformat(), "close": 200.0 - 3 * i}
        for i in range(44)
    ]
    assert em.in_stage_4(weekly, date(2026, 11, 10))
    rising = [{**b, "close": 100.0 + i} for i, b in enumerate(weekly)]
    crash = [*rising, {"t": "2026-11-09", "close": 1.0}]
    assert not em.in_stage_4(crash, date(2026, 11, 10))


async def test_screener_remembers_releases_that_did_not_jump(monkeypatch):
    reads = []

    async def reporters(now):
        return [{"symbol": "FLAT", "name": "Flat", "released_at": AFTER_CLOSE}]

    async def series(symbol, range_key):
        reads.append(symbol)
        return _bars(change=0.01)

    monkeypatch.setattr(em, "fetch_reporters", reporters)
    monkeypatch.setattr(em, "get_price_series", series)
    screener = em.Screener()
    assert await screener.signals(None, NOW) == []
    assert await screener.signals(None, NOW) == []
    assert reads == ["FLAT"]


@pytest.fixture
async def repo(db_engine):
    return AdvisorRepo(async_sessionmaker(db_engine, expire_on_commit=False))


class _Enricher:
    def __init__(self, price):
        self.price = price

    async def classify(self, symbols):
        return [
            {"symbol": s, "kind": "EQUITY", "financials": {"price": self.price}}
            for s in symbols
        ]


@pytest.fixture
def market(monkeypatch):
    """One confirmed signal for ACME and quiet weekly bars."""
    state = {"history": _history(0.10, 0.12, 0.25), "signal_date": "2026-11-06"}

    class Screener:
        async def signals(self, client, now):
            return [
                {
                    "symbol": "ACME",
                    "jump": {
                        "date": "2026-11-06",
                        "change_pct": 10,
                        "volume_ratio": 4,
                    },
                    "signal_date": state["signal_date"],
                    "close": 110.0,
                    "previous_growth": 0.12,
                    **state["history"][-1],
                }
            ]

    async def series(symbol, range_key):
        return [{"t": "2026-11-02", "close": 110.0}]

    async def history(client, symbol):
        return state["history"]

    monkeypatch.setattr(worker, "get_price_series", series)
    monkeypatch.setattr(worker, "get_sales_history", history)
    state["screener"] = Screener()
    return state


async def _trade(repo, market, now=NOW, price=112.0):
    return await worker.trade_once(
        repo, _Enricher(price), market["screener"], None, now
    )


async def test_trade_once_buys_once_and_sells_on_a_slowdown(repo, market):
    assert await _trade(repo, market) == {"sold": [], "bought": ["ACME"]}
    [call] = await repo.list_calls(strategy=worker.STRATEGY)
    assert call["price_at_call"] == 112.0
    assert "25%, up from 12%" in call["reasoning"]
    # Paper only: nothing reaches the owner's advice.
    assert await repo.list_calls() == []
    assert await _trade(repo, market) == {"sold": [], "bought": []}

    # A later report, filed after the entry, shows growth slowing.
    today = datetime.now(timezone.utc).date()
    market["history"] = _history(0.12, 0.25, 0.10, last_filed=today)
    assert await _trade(repo, market) == {"sold": ["ACME"], "bought": []}
    # The same release isn't bought again.
    assert await _trade(repo, market) == {"sold": [], "bought": []}


async def test_trade_once_skips_unusable_signals(repo, market):
    nothing = {"sold": [], "bought": []}
    # The signal's own session, and one too old to chase.
    same_day = datetime(2026, 11, 6, 16, 0, tzinfo=timezone.utc)
    assert await _trade(repo, market, now=same_day) == nothing
    late = datetime(2026, 11, 16, 16, 0, tzinfo=timezone.utc)
    assert await _trade(repo, market, now=late) == nothing
    # Priced as something else entirely.
    assert await _trade(repo, market, price=0.02) == nothing


async def test_api_refuses_manual_trades(monkeypatch):
    from fastapi import HTTPException

    from app.api.advisor import CallIn, create_call

    with pytest.raises(HTTPException) as refused:
        await create_call(
            CallIn(
                symbol="NVDA",
                action="buy",
                reasoning="by hand",
                strategy="earnings_momentum",
            )
        )
    assert refused.value.status_code == 422

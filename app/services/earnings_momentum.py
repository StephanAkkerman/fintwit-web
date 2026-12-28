"""Earnings jump + accelerating sales: the signal behind a paper strategy.

Two things must line up within about a month:

* **The jump**: on the first session after its results a stock rises 8% or
  more on at least 3x its normal volume and closes in the upper half of the
  day's range.
* **Sales speeding up**: the quarterly report (10-Q/10-K) shows sales growing
  20% or more on the year, at least 5 points faster than the quarter before
  and faster than two quarters back, with the margin up 2 points or more.

It is sold when a later report shows sales growth slowing by 5 points or more,
or when the weekly chart turns to stage 4 (rule 8), whichever comes first.

The thresholds are the ones of the 2011-2026 backtest that prompted the paper
trade. That test's lead rested on a handful of winners, which is why this is
paper only; don't tune the numbers here without re-running it.

Everything above "Live data" is pure. Sales come from SEC company facts and
are only used from the day they were filed; comparisons with a year earlier
use the figures known at that filing.
"""

import asyncio
import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import aiohttp
import httpx

from .fund_holdings_service import _user_agent as sec_user_agent
from .price_history_service import get_price_series
from .trend_stage import stage_at

logger = logging.getLogger(__name__)

NEW_YORK = ZoneInfo("America/New_York")

# --- The rule ----------------------------------------------------------------

MIN_JUMP_PCT = 8.0
MIN_VOLUME_RATIO = 3.0
VOLUME_DAYS = 50
MIN_GROWTH = 0.20
#: Growth must beat the previous quarter's by this much; falling short of it by
#: this much is what ends a position.
ACCELERATION = 0.05
MIN_MARGIN_GAIN = 0.02
MIN_SALES = 10_000_000
#: The report may be filed up to this many sessions before the jump, or after.
FILED_BEFORE = 3
FILED_AFTER = 30
#: A year of daily bars; younger listings were not part of the backtest.
MIN_BARS = 240

_SALES = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueGoodsNet",
    "RevenuesNetOfInterestExpense",
)
_COSTS = ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold")
_PROFITS = ("OperatingIncomeLoss", "NetIncomeLoss")


def _quarter_value(
    known: dict[tuple[date, date], float], end: date, tolerance: int
) -> Optional[float]:
    """The quarter ending about ``end``. A fourth quarter is rarely reported
    on its own, so it is the year minus its first nine months."""
    for (start, stop), value in known.items():
        if abs((stop - end).days) <= tolerance and 75 <= (stop - start).days <= 105:
            return value
    for (start, stop), value in known.items():
        if abs((stop - end).days) > tolerance:
            continue
        if not 340 <= (stop - start).days <= 385:
            continue
        for (start9, stop9), nine_months in known.items():
            if (
                abs((start9 - start).days) <= 5
                and 75 <= (stop - stop9).days <= 115
                and 255 <= (stop9 - start9).days <= 290
            ):
                return value - nine_months
    return None


def _quarters(facts: dict, tag: str) -> dict[date, tuple[date, float, Optional[float]]]:
    """``{quarter end: (filed, value, value a year earlier)}`` for one SEC tag,
    each as first reported."""
    concept = (facts.get("facts") or {}).get("us-gaap", {}).get(tag) or {}
    filings: dict[date, list[tuple[date, date, float]]] = {}
    for row in (concept.get("units") or {}).get("USD") or []:
        if row.get("start") and row.get("val") is not None and row.get("filed"):
            filings.setdefault(date.fromisoformat(row["filed"]), []).append(
                (
                    date.fromisoformat(row["start"]),
                    date.fromisoformat(row["end"]),
                    row["val"],
                )
            )

    known: dict[tuple[date, date], float] = {}
    quarters: dict[date, tuple[date, float, Optional[float]]] = {}
    for filed in sorted(filings):
        for start, end, value in filings[filed]:
            known[(start, end)] = value
        end = max(row[1] for row in filings[filed])
        # An amendment or a much later filing doesn't change what was known.
        if end in quarters or (filed - end).days > 130:
            continue
        value = _quarter_value(known, end, 0)
        if value is not None:
            year_ago = _quarter_value(known, end - timedelta(days=365), 12)
            quarters[end] = (filed, value, year_ago)
    return quarters


def sales_history(facts: dict) -> list[dict]:
    """Quarterly sales growth as it was reported, oldest first.

    :param facts: SEC ``companyfacts`` JSON.
    :return: ``{end, filed, sales, growth, margin_gain}`` per quarter; growth
        and margin gain are fractions against the same quarter a year earlier,
        ``None`` when the filing had nothing to compare with.
    """
    sales: dict[date, tuple[date, float, Optional[float]]] = {}
    for tag in _SALES:
        for end, row in _quarters(facts, tag).items():
            best = sales.get(end)
            # Several tags can cover a quarter: prefer one with a year-ago
            # figure, then the largest, which is the total.
            if row[1] > 0 and (
                best is None
                or (row[2] is not None, row[1]) > (best[2] is not None, best[1])
            ):
                sales[end] = row

    gross = _quarters(facts, "GrossProfit")
    costs = [_quarters(facts, tag) for tag in _COSTS]
    profits = [_quarters(facts, tag) for tag in _PROFITS]

    def margin_gain(end: date, total: float, total_before: float) -> Optional[float]:
        if end in gross:
            _, now, before = gross[end]
            if before is not None:
                return now / total - before / total_before
        else:
            for cost in costs:
                if end in cost:
                    _, now, before = cost[end]
                    if before is not None:
                        return before / total_before - now / total
                    break
        for profit in profits:
            if end in profit:
                _, now, before = profit[end]
                if before is None:
                    return None
                return now / total - before / total_before
        return None

    history = []
    for end in sorted(sales):
        filed, total, before = sales[end]
        comparable = before is not None and before > 0
        history.append(
            {
                "end": end,
                "filed": filed,
                "sales": total,
                "growth": total / before - 1 if comparable else None,
                "margin_gain": margin_gain(end, total, before) if comparable else None,
            }
        )
    return history


def _previous(history: list[dict], index: int) -> Optional[dict]:
    """The quarter right before ``history[index]``, if it was reported."""
    if index < 1:
        return None
    gap = (history[index]["end"] - history[index - 1]["end"]).days
    return history[index - 1] if 75 <= gap <= 110 else None


def is_speeding_up(history: list[dict], index: int) -> bool:
    """Whether the report at ``index`` meets the sales half of the rule."""
    previous = _previous(history, index)
    before = _previous(history, index - 1) if previous else None
    row = history[index]
    if (
        previous is None
        or before is None
        or None
        in (row["growth"], row["margin_gain"], previous["growth"], before["growth"])
    ):
        return False
    return (
        row["sales"] >= MIN_SALES
        and row["growth"] >= MIN_GROWTH
        and row["growth"] >= previous["growth"] + ACCELERATION
        and row["growth"] > before["growth"]
        and row["margin_gain"] >= MIN_MARGIN_GAIN
    )


def slowdown_since(history: list[dict], since: date) -> Optional[dict]:
    """The first report filed on or after ``since`` whose sales growth fell
    ``ACCELERATION`` or more below the quarter before, with that quarter's
    growth as ``previous_growth``."""
    for index, row in enumerate(history):
        previous = _previous(history, index)
        if row["filed"] < since or previous is None:
            continue
        if row["growth"] is None or previous["growth"] is None:
            continue
        if row["growth"] < previous["growth"] - ACCELERATION:
            return {**row, "previous_growth": previous["growth"]}
    return None


def finished_bars(bars: list[dict], now: datetime) -> list[dict]:
    """Daily bars without today's while the session can still move it."""
    local = now.astimezone(NEW_YORK)
    done = local.hour >= 17
    today = local.date().isoformat()
    return [b for b in bars if b["t"][:10] < today or (done and b["t"][:10] == today)]


def earnings_jump(bars: list[dict], released_at: datetime) -> Optional[dict]:
    """How the first session after a release traded.

    :param bars: Chronological finished daily ``{t, close, high, low, volume}``.
    :param released_at: When the results came out; after 16:00 New York time
        the reaction is the next session.
    :return: ``{index, date, change_pct, volume_ratio, jumped}``, or ``None``
        while that session isn't finished or when there is too little history.
    """
    local = released_at.astimezone(NEW_YORK)
    day = local.date() + timedelta(days=1 if local.hour >= 16 else 0)
    index = next(
        (i for i, b in enumerate(bars) if b["t"][:10] >= day.isoformat()), None
    )
    if index is None or index < VOLUME_DAYS:
        return None
    volumes = [
        b["volume"]
        for b in bars[index - VOLUME_DAYS : index]
        if b.get("volume") is not None
    ]
    bar, before = bars[index], bars[index - 1]["close"]
    if len(volumes) < VOLUME_DAYS * 0.8 or not sum(volumes) or not before:
        return None
    change = (bar["close"] / before - 1) * 100
    ratio = (bar.get("volume") or 0) / (sum(volumes) / len(volumes))
    spread = bar["high"] - bar["low"]
    return {
        "index": index,
        "date": bar["t"][:10],
        "change_pct": change,
        "volume_ratio": ratio,
        "jumped": change >= MIN_JUMP_PCT
        and ratio >= MIN_VOLUME_RATIO
        and spread > 0
        and (bar["close"] - bar["low"]) / spread >= 0.5,
    }


def find_signal(bars: list[dict], jump: dict, history: list[dict]) -> Optional[dict]:
    """The report that confirms a jump, or ``None`` (not yet, or never).

    :return: The report's row plus ``signal_date``: the session after which
        both halves were public, so the earliest entry is the next one.
    """
    days = [b["t"][:10] for b in bars]
    for index, row in enumerate(history):
        filed = row["filed"].isoformat()
        session = next((i for i, day in enumerate(days) if day >= filed), len(days))
        if not -FILED_BEFORE <= session - jump["index"] <= FILED_AFTER:
            continue
        if is_speeding_up(history, index):
            return {
                **row,
                "previous_growth": history[index - 1]["growth"],
                "signal_date": max(jump["date"], filed),
            }
    return None


def in_stage_4(weekly: list[dict], today: date) -> bool:
    """Whether the last *finished* week closed in stage 4 (rule 8)."""
    this_week = today.isocalendar()[:2]
    closes = [
        b["close"]
        for b in weekly
        if date.fromisoformat(b["t"][:10]).isocalendar()[:2] < this_week
    ]
    return bool(closes) and stage_at(closes, len(closes) - 1) == 4


# --- Live data ---------------------------------------------------------------

_SCANNER_URL = "https://scanner.tradingview.com/america/scan"
_SCANNER_TIMEOUT = aiohttp.ClientTimeout(total=20)
_SCANNER_COLUMNS = ["name", "description", "earnings_release_date"]
_MAX_SCANNER_ROWS = 1500
#: Calendar days covering ``FILED_AFTER`` sessions.
LOOKBACK_DAYS = 45
#: TradingView's own sales growth only narrows the list, so it sits below the
#: rule's 20%: SEC filings have the last word.
_PREFILTER_GROWTH_PCT = 15
MIN_PRICE = 3
MIN_DOLLAR_VOLUME = 10_000_000

_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
_TICKERS_TTL = 24 * 3600
#: SEC allows 10 requests a second; one at a time with this gap stays well below.
_SEC_GAP_SECONDS = 0.15

_sec_lock = asyncio.Lock()
_ciks: tuple[float, dict[str, int]] | None = None


def _reset_cache_for_tests() -> None:
    global _ciks
    _ciks = None


async def _sec_json(client: httpx.AsyncClient, url: str) -> Optional[dict]:
    async with _sec_lock:
        try:
            response = await client.get(
                url, headers={"User-Agent": sec_user_agent()}, timeout=30
            )
        except httpx.RequestError as exc:
            logger.warning("[earnings-momentum] request failed %s: %r", url, exc)
            return None
        finally:
            await asyncio.sleep(_SEC_GAP_SECONDS)
    if response.status_code != 200:
        logger.warning(
            "[earnings-momentum] %s returned status=%s", url, response.status_code
        )
        return None
    try:
        return response.json()
    except ValueError:
        return None


async def get_sales_history(
    client: httpx.AsyncClient, symbol: str
) -> Optional[list[dict]]:
    """:func:`sales_history` for a ticker; ``None`` when SEC has no such
    company or could not be reached."""
    global _ciks
    if _ciks is None or time.time() - _ciks[0] > _TICKERS_TTL:
        payload = await _sec_json(client, _TICKERS_URL)
        if payload is None:
            return None
        _ciks = (
            time.time(),
            {row["ticker"].upper(): int(row["cik_str"]) for row in payload.values()},
        )
    cik = _ciks[1].get(symbol)
    if cik is None:
        return None
    facts = await _sec_json(client, _FACTS_URL.format(cik=cik))
    return None if facts is None else sales_history(facts)


def parse_reporter(row: dict) -> Optional[dict]:
    """Map one scanner row to ``{symbol, name, released_at}``."""
    values = row.get("d") if isinstance(row, dict) else None
    if not isinstance(values, list) or len(values) < len(_SCANNER_COLUMNS):
        return None
    symbol, name, released = values[:3]
    if not isinstance(symbol, str) or not isinstance(released, (int, float)):
        return None
    return {
        # TradingView writes share classes with a dot (BRK.B), Yahoo and the
        # SEC with a dash.
        "symbol": symbol.replace(".", "-").upper(),
        "name": name or symbol,
        "released_at": datetime.fromtimestamp(released, tz=timezone.utc),
    }


async def fetch_reporters(now: datetime) -> Optional[list[dict]]:
    """US stocks that reported in the last ``LOOKBACK_DAYS`` with fast-growing
    sales, or ``None`` when TradingView's scanner could not be reached."""
    since = int((now - timedelta(days=LOOKBACK_DAYS)).timestamp())
    payload = {
        "columns": _SCANNER_COLUMNS,
        "filter": [
            {"left": "type", "operation": "equal", "right": "stock"},
            {
                "left": "subtype",
                "operation": "in_range",
                "right": ["common", "foreign-issuer"],
            },
            {
                "left": "exchange",
                "operation": "in_range",
                "right": ["NYSE", "NASDAQ", "AMEX"],
            },
            {"left": "close", "operation": "egreater", "right": MIN_PRICE},
            {
                "left": "AvgValue.Traded_30d",
                "operation": "egreater",
                "right": MIN_DOLLAR_VOLUME,
            },
            {"left": "earnings_release_date", "operation": "egreater", "right": since},
            {
                "left": "total_revenue_yoy_growth_fq",
                "operation": "egreater",
                "right": _PREFILTER_GROWTH_PCT,
            },
        ],
        "sort": {"sortBy": "earnings_release_date", "sortOrder": "desc"},
        "range": [0, _MAX_SCANNER_ROWS],
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                _SCANNER_URL, json=payload, timeout=_SCANNER_TIMEOUT
            ) as resp:
                if resp.status != 200:
                    logger.warning(
                        "[earnings-momentum] scanner returned status=%s", resp.status
                    )
                    return None
                body = await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
        logger.warning("[earnings-momentum] scanner request failed: %r", exc)
        return None
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list):
        return None
    return [r for r in (parse_reporter(row) for row in data) if r is not None]


class Screener:
    """Finds signals, remembering which releases did not jump.

    A release's reaction never changes once its session is over, so a pass only
    reads daily bars for new releases and for jumps still waiting for their
    quarterly report. The memory is rebuilt after a restart.
    """

    def __init__(self) -> None:
        self._dismissed: set[tuple[str, datetime]] = set()

    async def signals(
        self, client: httpx.AsyncClient, now: datetime
    ) -> Optional[list[dict]]:
        """Every stock whose jump is confirmed by its quarterly report, newest
        first; ``None`` when the scanner could not be reached."""
        reporters = await fetch_reporters(now)
        if reporters is None:
            return None
        keys = {(r["symbol"], r["released_at"]) for r in reporters}
        self._dismissed &= keys
        found = []
        for reporter in reporters:
            key = (reporter["symbol"], reporter["released_at"])
            if key in self._dismissed:
                continue
            bars = finished_bars(await get_price_series(reporter["symbol"], "1Y"), now)
            if not bars:
                continue
            jump = earnings_jump(bars, reporter["released_at"])
            if jump is None:
                continue
            if not jump["jumped"] or len(bars) < MIN_BARS:
                self._dismissed.add(key)
                continue
            history = await get_sales_history(client, reporter["symbol"])
            signal = find_signal(bars, jump, history) if history else None
            if signal is not None:
                found.append(
                    {**reporter, "jump": jump, **signal, "close": bars[-1]["close"]}
                )
        return sorted(found, key=lambda s: s["signal_date"], reverse=True)

"""Background worker that paper-trades the earnings-momentum signal.

The other paper strategies are judged and logged by the market check. This one
is fully mechanical, so the server trades it: every pass during the NYSE
session sells positions whose exit rule is met and buys new signals, through
the same journal (``advisor_calls`` tagged ``earnings_momentum``). It never
touches the owner's advice, strategy or broker.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

import httpx

from ..infra.repos import AdvisorRepo
from ..services.advisor import build_paper_portfolios, price_from_assets
from ..services.earnings_momentum import (
    NEW_YORK,
    Screener,
    get_sales_history,
    in_stage_4,
    slowdown_since,
)
from ..services.market_hours_service import get_stock_market_hours
from ..services.price_history_service import get_price_series
from .enricher import AssetEnricher
from .monitor import MONITOR

logger = logging.getLogger(__name__)

STRATEGY = "earnings_momentum"
DEFAULT_INTERVAL = 3 * 3600
#: How often to look whether the market has opened.
CLOSED_INTERVAL = 900
#: A signal older than this (the server was down, or was only just installed)
#: is not chased.
MAX_SIGNAL_AGE = timedelta(days=7)
#: The quote must be near the stock's last close; otherwise the ticker was
#: priced as something else (a coin with the same symbol).
MAX_PRICE_GAP = 0.4
_MIN_BACKOFF = 300
_MAX_BACKOFF = 3600


async def _price(
    enricher: AssetEnricher, symbol: str, last_close: float
) -> tuple[float, str | None] | None:
    price, kind = price_from_assets(await enricher.classify([symbol]), symbol)
    if price is None or abs(price / last_close - 1) > MAX_PRICE_GAP:
        logger.warning(
            "[earnings-momentum] no usable price for %s (got %s, last close %s)",
            symbol,
            price,
            last_close,
        )
        return None
    return price, kind


async def _log(
    repo: AdvisorRepo, symbol: str, action: str, priced: tuple, reasoning: str
) -> None:
    await repo.create_call(
        {
            "symbol": symbol,
            "action": action,
            "conviction": None,
            "price_at_call": priced[0],
            "asset_kind": priced[1],
            "reasoning": reasoning,
            "rule": None,
            "strategy": STRATEGY,
        }
    )
    logger.info("[earnings-momentum] paper %s %s at %s", action, symbol, priced[0])


async def _exit_reason(
    client: httpx.AsyncClient, position: dict, weekly: list[dict], today: date
) -> str | None:
    entered = date.fromisoformat(position["entered_at"][:10])
    # Only a week that closed while the position was held can end it.
    held_a_close = entered.isocalendar()[:2] < today.isocalendar()[:2]
    if held_a_close and in_stage_4(weekly, today):
        return "The weekly chart turned to stage 4: below a falling 30-week average."
    history = await get_sales_history(client, position["symbol"])
    slower = slowdown_since(history or [], entered)
    if slower is None:
        return None
    return (
        f"Sales growth slowed to {slower['growth']:.0%} from "
        f"{slower['previous_growth']:.0%} the quarter before "
        f"(report filed {slower['filed']})."
    )


async def trade_once(
    repo: AdvisorRepo,
    enricher: AssetEnricher,
    screener: Screener,
    client: httpx.AsyncClient,
    now: datetime | None = None,
) -> dict | None:
    """One pass: exits first, then entries. Call it while the NYSE is open.

    :return: ``{sold, bought}`` tickers, or ``None`` when the scan failed
        (exits are still handled).
    """
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(NEW_YORK).date()
    calls = [c for c in await repo.paper_calls() if c["strategy"] == STRATEGY]
    book = next(
        p for p in build_paper_portfolios(calls, {}) if p["strategy"] == STRATEGY
    )
    held = {p["symbol"]: p for p in book["positions"] if p["status"] == "open"}

    sold = []
    for symbol, position in held.items():
        weekly = await get_price_series(symbol, "5Y")
        if not weekly:
            continue
        reason = await _exit_reason(client, position, weekly, today)
        priced = reason and await _price(enricher, symbol, weekly[-1]["close"])
        if priced:
            await _log(repo, symbol, "sell", priced, reason)
            sold.append(symbol)

    signals = await screener.signals(client, now)
    if signals is None:
        return None
    bought = []
    for signal in signals:
        symbol = signal["symbol"]
        signalled = date.fromisoformat(signal["signal_date"])
        # Both halves were only known after that session, so buy a later one.
        if not signalled < today <= signalled + MAX_SIGNAL_AGE:
            continue
        # One trade per release: still held, or bought and sold since the jump.
        if symbol in held or any(
            c["symbol"] == symbol
            and c["action"] == "buy"
            and c["called_at"][:10] > signal["jump"]["date"]
            for c in calls
        ):
            continue
        priced = await _price(enricher, symbol, signal["close"])
        if not priced:
            continue
        jump = signal["jump"]
        await _log(
            repo,
            symbol,
            "buy",
            priced,
            f"Up {jump['change_pct']:.0f}% on its results ({jump['date']}) at "
            f"{jump['volume_ratio']:.1f}x normal volume. Sales grew "
            f"{signal['growth']:.0%}, up from {signal['previous_growth']:.0%} the "
            f"quarter before, with the margin up "
            f"{signal['margin_gain'] * 100:.0f} points on the year "
            f"(report filed {signal['filed']}).",
        )
        bought.append(symbol)
    return {"sold": sold, "bought": bought}


async def _nyse_open() -> bool:
    rows = await get_stock_market_hours() or []
    return any(r["exchange"] == "NYSE" and r["session"] == "Open" for r in rows)


async def run_earnings_momentum(
    repo: AdvisorRepo, client: httpx.AsyncClient, interval: int = DEFAULT_INTERVAL
) -> None:
    """Trade the paper book every ``interval`` seconds while the NYSE is open."""
    enricher = AssetEnricher()
    screener = Screener()
    backoff = _MIN_BACKOFF
    while True:
        try:
            if not await _nyse_open():
                MONITOR.ok("earnings-momentum")
                await asyncio.sleep(CLOSED_INTERVAL)
                continue
            result = await trade_once(repo, enricher, screener, client)
            if result is None:
                MONITOR.fail("earnings-momentum", "The earnings scan failed")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, _MAX_BACKOFF)
                continue
            MONITOR.ok("earnings-momentum")
            backoff = _MIN_BACKOFF
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            MONITOR.fail("earnings-momentum", exc)
            logger.error("[earnings-momentum] error: %r, retrying in %ds", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, _MAX_BACKOFF)

"""What the paper strategies are measured against: VWCE, the owner's core ETF.

VWCE trades in euros and the paper positions in dollars, so its closes are
converted at the same day's EUR/USD rate. A trade and its benchmark are then in
one currency, and which currency that is doesn't change who is ahead.
"""

import asyncio
from bisect import bisect_right

from .price_history_service import get_price_series

BENCHMARK = "VWCE"
_BENCHMARK_SYMBOL = "VWCE.DE"
_FX_SYMBOL = "EURUSD=X"


def _on_or_before(series: list[dict], day: str) -> float | None:
    index = bisect_right([p["t"][:10] for p in series], day)
    return series[index - 1]["close"] if index else None


def to_dollars(etf: list[dict], fx: list[dict]) -> list[dict]:
    """Daily ``{t, close}`` in USD from euro closes and EUR/USD closes."""
    points = []
    for point in etf:
        day = point["t"][:10]
        rate = _on_or_before(fx, day)
        if rate:
            points.append({"t": day, "close": point["close"] * rate})
    return points


def benchmark_return(series: list[dict], start: str, end: str) -> float | None:
    """Percent return between two ISO dates, each at the last close on or
    before it; ``None`` when the series doesn't reach back that far."""
    before = _on_or_before(series, start[:10])
    after = _on_or_before(series, end[:10])
    if not before or not after:
        return None
    return (after / before - 1) * 100.0


async def get_benchmark() -> list[dict]:
    """VWCE's daily closes in USD over three years; empty when unavailable."""
    etf, fx = await asyncio.gather(
        get_price_series(_BENCHMARK_SYMBOL, "BACKTEST"),
        get_price_series(_FX_SYMBOL, "BACKTEST"),
    )
    return to_dollars(etf, fx)

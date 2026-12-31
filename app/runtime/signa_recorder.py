"""Background worker that saves Signa data its API only serves for today.

Signa's combined score has a history (``get_consensus_history``), but the
inputs that could matter on their own do not: the daily scans that carry each
agent's reason (news sentiment, LLM votes, alpha factors), Unusual Whales'
options flow, and the agent-scored curated flow. Saving them as they appear is
what makes them testable later.

Cost against the shared 1000-calls-a-day Signa quota: three scan calls once
per NYSE session, and three flow calls per pass while the market is open
(plus one pass just after the close), so about 40 calls a day at the default
30-minute interval.
"""

import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import exchange_calendars as xcals
import pandas as pd

from ..infra.repos import SignaRecordRepo
from ..services.market_breadth_service import session_date
from ..services.signa import SignaClient
from .monitor import MONITOR

logger = logging.getLogger(__name__)

DEFAULT_INTERVAL = 1800  # 30 minutes
DEFAULT_RETENTION_DAYS = 400
_MIN_BACKOFF = 30
_MAX_BACKOFF = 900

#: Signa's scan direction filter, and the most rows it returns per call.
SCAN_DIRECTIONS = ("BULLISH", "BEARISH", "NEUTRAL")
SCAN_LIMIT = 100
#: The most events each flow tool returns per call.
RAW_FLOW_LIMIT = 200
OPTIONS_FLOW_LIMIT = 50
CURATED_FLOW_LIMIT = 100
#: Flow is still recorded this long after the close, to catch the last hour.
AFTER_CLOSE = timedelta(minutes=45)

_client = SignaClient(cache_ttl_seconds=0)
_calendar: xcals.ExchangeCalendar | None = None


def _market_open(now: datetime) -> bool:
    """Whether NYSE is open now or was open within ``AFTER_CLOSE``."""
    global _calendar
    if _calendar is None:
        _calendar = xcals.get_calendar("XNYS")
    for moment in (now, now - AFTER_CLOSE):
        minute = pd.Timestamp(moment).floor("min")
        if minute.tzinfo is None:
            minute = minute.tz_localize("UTC")
        try:
            if _calendar.is_open_on_minute(minute):
                return True
        except ValueError:  # outside the calendar's range
            return False
    return False


def _symbol(value: Any) -> str | None:
    text = str(value or "").strip().upper()
    return text or None


def _digest(*parts: Any) -> str:
    raw = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode()).hexdigest()


def _items(payload: Any, *keys: str) -> list[dict]:
    """The list of dicts under the first of ``keys`` that holds one."""
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)]
    return []


def scan_records(direction: str, payload: Any, session: str) -> list[dict]:
    """One record per ticker of a ``scan_symbols`` answer."""
    records = []
    for item in _items(payload, "results", "symbols"):
        symbol = _symbol(item.get("ticker") or item.get("symbol"))
        if symbol is None:
            continue
        records.append(
            {
                "record_key": f"{session}:{direction}:{symbol}",
                "symbol": symbol,
                "session_date": session,
                "payload": {"scan_direction": direction, **item},
            }
        )
    return records


def raw_flow_records(payload: Any, session: str) -> list[dict]:
    """One record per ``get_raw_flow`` event, keyed by Signa's event id."""
    return [
        {
            "record_key": str(item.get("id") or _digest(item)),
            "symbol": _symbol(item.get("symbol")),
            "session_date": session,
            "payload": item,
        }
        for item in _items(payload, "events", "flow", "results", "data")
    ]


def options_flow_records(payload: Any, session: str) -> list[dict]:
    """One record per ``get_options_flow`` alert.

    Alerts carry no id, and their volume grows while the contract keeps
    trading, so the key is the contract plus when and why it was flagged.
    """
    records = []
    for item in _items(payload, "alerts", "data", "results", "flow"):
        key = _digest(
            item.get("ticker"),
            item.get("type"),
            item.get("strike"),
            item.get("expiry"),
            item.get("alert_rule"),
            item.get("start_time"),
        )
        records.append(
            {
                "record_key": key,
                "symbol": _symbol(item.get("ticker")),
                "session_date": session,
                "payload": item,
            }
        )
    return records


def curated_flow_records(payload: Any, session: str) -> list[dict]:
    """One record per ``get_curated_flow`` event (agent-scored flow)."""
    records = []
    for item in _items(payload, "events"):
        flow = item.get("flow_events") or {}
        key = item.get("id") or flow.get("id") or _digest(item)
        records.append(
            {
                "record_key": str(key),
                "symbol": _symbol(flow.get("symbol") or item.get("symbol")),
                "session_date": session,
                "payload": item,
            }
        )
    return records


async def capture_scans(
    repo: SignaRecordRepo, session: str, client: SignaClient = _client
) -> int:
    """Save the session's bullish, bearish and neutral scans; return rows stored."""
    stored = 0
    for direction in SCAN_DIRECTIONS:
        payload = await client.call_tool(
            "scan_symbols", {"direction": direction, "limit": SCAN_LIMIT}
        )
        records = scan_records(direction, payload, session)
        if records:
            await repo.upsert_many("scan", records)
            stored += len(records)
    return stored


async def capture_flow(
    repo: SignaRecordRepo, session: str, client: SignaClient = _client
) -> dict[str, int]:
    """Save the latest raw, alert and curated options flow; return new rows per kind."""
    feeds = (
        ("raw_flow", "get_raw_flow", {"limit": RAW_FLOW_LIMIT}, raw_flow_records),
        (
            "options_flow",
            "get_options_flow",
            {"limit": OPTIONS_FLOW_LIMIT},
            options_flow_records,
        ),
        (
            "curated_flow",
            "get_curated_flow",
            {"limit": CURATED_FLOW_LIMIT},
            curated_flow_records,
        ),
    )
    new: dict[str, int] = {}
    for kind, tool, arguments, to_records in feeds:
        payload = await client.call_tool(tool, arguments)
        new[kind] = await repo.upsert_many(kind, to_records(payload, session))
    return new


async def record_once(
    repo: SignaRecordRepo,
    now: datetime | None = None,
    client: SignaClient = _client,
) -> dict[str, int]:
    """One pass: scans if this session has none yet, flow while the market is open.

    :return: Rows stored per kind; empty when nothing was due.
    """
    now = now or datetime.now(timezone.utc)
    session = session_date(now)
    if session is None:
        return {}
    result: dict[str, int] = {}
    if not await repo.has_session("scan", session):
        result["scan"] = await capture_scans(repo, session, client)
    if _market_open(now):
        result.update(await capture_flow(repo, session, client))
    return result


async def run_signa_recorder(
    repo: SignaRecordRepo,
    interval: int = DEFAULT_INTERVAL,
    retention_days: int = DEFAULT_RETENTION_DAYS,
) -> None:
    """Record Signa's live-only data every ``interval`` seconds.

    :param repo: Where records are stored.
    :param interval: Seconds between passes.
    :param retention_days: Records older than this are pruned.
    """
    backoff = _MIN_BACKOFF
    while True:
        try:
            stored = await record_once(repo)
            if stored:
                logger.info(
                    "[signa-recorder] stored %s",
                    ", ".join(f"{kind}={n}" for kind, n in stored.items()),
                )
                await repo.prune(keep_days=retention_days)
            MONITOR.ok("signa-recorder")
            backoff = _MIN_BACKOFF
            await asyncio.sleep(interval)

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            MONITOR.fail("signa-recorder", exc)
            logger.error("[signa-recorder] error: %r — retrying in %ds", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, _MAX_BACKOFF)

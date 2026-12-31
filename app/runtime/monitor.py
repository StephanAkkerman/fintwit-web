"""What every background job and data source is doing, for the status page.

Workers swallow their own errors and retry, so a feed can stay broken for weeks
with nothing but a log line to show for it. Each worker reports its passes to
``MONITOR`` with :meth:`Monitor.ok` and :meth:`Monitor.fail`; data sources that
are only fetched when the dashboard asks are reported by
:class:`SourceMonitorMiddleware`, from the status their endpoint answered with.

The record is saved next to the heartbeat, so "last worked on 18 November"
survives restarts.
"""

import asyncio
import json
import logging
import os
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_PATH = "state/monitor.json"
_MAX_ERROR_LENGTH = 300

#: Endpoints that fetch an upstream on request and answer 5xx when it fails.
#: Per-symbol lookups are left out: an unknown symbol is not a broken source.
SOURCES = {
    "/api/binance/gainers-losers": "Binance gainers and losers",
    "/api/earnings/calendar": "Earnings calendar",
    "/api/earnings/results": "Earnings results",
    "/api/events/economic": "Economic events",
    "/api/fear-greed": "Crypto fear and greed",
    "/api/forex/macro": "Forex macro",
    "/api/fx/rates": "Exchange rates",
    "/api/market/breadth": "Market breadth",
    "/api/market/positioning": "Market positioning",
    "/api/market/world-indices": "World indices",
    "/api/markets/movers": "Market movers by country",
    "/api/news/overview": "News overview",
    "/api/options/overview": "Options overview",
    "/api/options/put-call": "Put/call ratio",
    "/api/reddit/wsb": "WallStreetBets posts",
    "/api/sector-rotation": "Sector rotation",
    "/api/spy-heatmap": "S&P 500 heatmap",
    "/api/stock-halts": "Stock halts",
    "/api/stocks/congress-trades": "Congress trades",
    "/api/stocks/extended-hours": "Extended hours",
    "/api/stocks/fear-greed": "Stock fear and greed",
    "/api/stocks/fund-holdings": "Fund holdings",
    "/api/stocks/insider-trades": "Insider trades",
    "/api/stocks/market-movers": "US market movers",
    "/api/stocktwits": "StockTwits",
    "/api/treemap": "Crypto treemap",
    "/api/trending-crypto": "Trending crypto",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Monitor:
    """Last success and current failure of each job and source.

    Parameters
    ----------
    now : Callable[[], datetime]
        Clock, replaced in tests.
    """

    def __init__(self, now: Callable[[], datetime] = _utcnow):
        self._now = now
        # save() runs in the heartbeat's worker thread.
        self._lock = threading.Lock()
        self._records: dict[str, dict] = {}
        self._jobs: dict[str, dict] = {}
        self._path: Path | None = None
        self._write_failed = False

    def ok(self, key: str, duration_ms: int | None = None) -> None:
        """Record a pass that worked, which ends any failure in progress."""
        now = self._now().isoformat()
        with self._lock:
            self._records[key] = {
                "last_attempt": now,
                "last_success": now,
                "duration_ms": duration_ms,
            }

    def fail(
        self, key: str, error: BaseException | str, duration_ms: int | None = None
    ) -> None:
        """Record a pass that failed.

        The error that started the outage is kept beside the latest one: a
        service that locks out repeated attempts otherwise hides why the first
        one was refused.
        """
        if isinstance(error, BaseException):
            error = f"{type(error).__name__}: {error}"
        message = error[:_MAX_ERROR_LENGTH]
        now = self._now().isoformat()
        with self._lock:
            record = self._records.setdefault(key, {})
            if not record.get("failures"):
                record.update(failures=0, failing_since=now, first_error=message)
            record["failures"] += 1
            record["last_attempt"] = now
            record["last_error"] = message
            record["duration_ms"] = duration_ms

    def track(
        self,
        key: str,
        label: str,
        task: asyncio.Task | None,
        interval: int | None = None,
    ) -> None:
        """List a background job on the status page.

        Parameters
        ----------
        key : str
            The key the worker reports under.
        label : str
            Name shown on the page.
        task : asyncio.Task | None
            The running worker; ``None`` lists the job as switched off.
        interval : int | None
            Seconds between passes, from which "overdue" follows. ``None``
            for workers without a fixed rhythm.
        """
        self._jobs[key] = {
            "label": label,
            "task": task,
            # Two missed passes plus slack for slow ones.
            "stale_after": interval * 2 + 600 if interval else None,
            "tracked_at": self._now(),
        }

    def jobs(self) -> list[dict]:
        """Every tracked job; ``state`` is one of ``ok``, ``failing``,
        ``stale`` (no pass for over two intervals), ``stopped`` (its task
        ended), ``starting`` or ``off``."""
        return [
            self._row(key, job["label"], self._job_state(key, job))
            for key, job in self._jobs.items()
        ]

    def sources(self) -> list[dict]:
        """Every on-demand source; ``state`` is ``ok``, ``failing`` or
        ``unknown`` (not asked for yet)."""
        rows = []
        for path, label in SOURCES.items():
            record = self._records.get(path)
            if not record:
                state = "unknown"
            else:
                state = "failing" if record.get("failures") else "ok"
            rows.append(self._row(path, label, state))
        return rows

    def load(self, path: str | os.PathLike) -> None:
        """Continue from the record at ``path`` and save there from now on."""
        self._path = Path(path)
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:
            logger.warning("[monitor] ignoring %s: %r", self._path, exc)
            return
        if isinstance(data, dict):
            with self._lock:
                self._records = {k: v for k, v in data.items() if isinstance(v, dict)}

    def save(self) -> None:
        """Write the record to disk, replacing the file atomically."""
        if self._path is None:
            return
        temporary = self._path.with_suffix(".tmp")
        try:
            with self._lock:
                content = json.dumps(self._records)
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(content, encoding="utf-8")
            os.replace(temporary, self._path)
        except OSError as exc:
            if not self._write_failed:
                logger.warning("[monitor] cannot write %s: %r", self._path, exc)
            self._write_failed = True

    def _job_state(self, key: str, job: dict) -> str:
        task = job["task"]
        if task is None:
            return "off"
        record = self._records.get(key, {})
        if task.done():
            return "stopped"
        if record.get("failures"):
            return "failing"
        success = record.get("last_success")
        if job["stale_after"] is not None:
            # Time the backend was down does not count against the job.
            since = job["tracked_at"]
            if success:
                since = max(since, datetime.fromisoformat(success))
            if self._now() - since > timedelta(seconds=job["stale_after"]):
                return "stale"
        return "ok" if success else "starting"

    def _row(self, key: str, label: str, state: str) -> dict:
        record = self._records.get(key, {})
        return {
            "key": key,
            "label": label,
            "state": state,
            "last_attempt": record.get("last_attempt"),
            "last_success": record.get("last_success"),
            "failing_since": record.get("failing_since"),
            "failures": record.get("failures", 0),
            "last_error": record.get("last_error"),
            "first_error": record.get("first_error"),
            "duration_ms": record.get("duration_ms"),
        }


#: The one monitor every worker and the middleware report to.
MONITOR = Monitor()


class SourceMonitorMiddleware:
    """Report each :data:`SOURCES` endpoint's answers to a monitor.

    Plain ASGI rather than ``BaseHTTPMiddleware``, which would sit between the
    client and the ``/api/stream`` event stream.
    """

    def __init__(self, app, monitor: Monitor = MONITOR):
        self._app = app
        self._monitor = monitor

    async def __call__(self, scope, receive, send):
        path = scope.get("path")
        if scope["type"] != "http" or scope["method"] != "GET" or path not in SOURCES:
            await self._app(scope, receive, send)
            return

        started = time.perf_counter()

        async def report(message):
            if message["type"] == "http.response.start":
                elapsed = round((time.perf_counter() - started) * 1000)
                status = message["status"]
                if status >= 500:
                    self._monitor.fail(path, f"Answered HTTP {status}", elapsed)
                elif status < 300:
                    self._monitor.ok(path, elapsed)
                # Anything else (bad key, bad parameter) is the caller's error.
            await send(message)

        await self._app(scope, receive, report)

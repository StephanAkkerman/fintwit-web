"""Answer the dashboard's slow endpoints from their last good response.

Several widgets take 5-25 seconds because their endpoint waits on Yahoo, Nasdaq
or a large aggregation. :class:`SavedResponsesMiddleware` keeps the last good
response of the endpoints in ``ROUTES``: a request is answered from it at once,
and when it has aged a new one is fetched in the background for next time. When
an upstream is down, the last good response stands in for it.

:func:`run_saved_response_refresh` requests the URLs in ``WARM_URLS`` on a
schedule, so the first visit after a while doesn't wait either.
"""

import asyncio
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode

from .monitor import MONITOR

logger = logging.getLogger(__name__)

DEFAULT_INTERVAL = 600
#: Nobody has opened the dashboard for this long: refresh less often.
IDLE_AFTER = 3600
IDLE_FACTOR = 3
#: Let the backend finish starting before adding work.
_WARM_START_DELAY = 30
#: After a failure, repeat it this long instead of waiting on the upstream again.
_RETRY_AFTER = 60
#: Filters (a user, a symbol) make extra variants of a URL; keep the latest ones.
_MAX_ENTRIES = 100
_WARM_FLAG = "saved_responses.warm"

_MINUTE = 60
_HOUR = 3600


def _now() -> float:
    return time.monotonic()


@dataclass(frozen=True)
class Policy:
    """How old a saved response may be, in seconds.

    :param fresh: Served as is. Short where the service has its own cache.
    :param keep: Still served while a new one is fetched; older is discarded,
        so prices are never shown from yesterday.
    """

    fresh: float
    keep: float


_PRICES = Policy(fresh=_MINUTE, keep=_HOUR)

ROUTES: dict[str, Policy] = {
    "/api/earnings/calendar": Policy(5 * _MINUTE, 24 * _HOUR),
    "/api/earnings/results": Policy(5 * _MINUTE, 24 * _HOUR),
    "/api/forex/macro": _PRICES,
    "/api/market/world-indices": _PRICES,
    "/api/news/overview": Policy(_MINUTE, 6 * _HOUR),
    "/api/options/gamma-exposure": _PRICES,
    "/api/options/overview": _PRICES,
    "/api/overview/macro-strip": _PRICES,
    "/api/overview/trend-summary": Policy(5 * _MINUTE, _HOUR),
    "/api/sector-rotation": Policy(15 * _MINUTE, 24 * _HOUR),
    "/api/stocks/extended-hours": _PRICES,
    "/api/stocks/market-movers": _PRICES,
    "/api/traders/leaderboard": Policy(15 * _MINUTE, 24 * _HOUR),
}

#: The URLs the dashboard requests with its default filters.
WARM_URLS: tuple[str, ...] = (
    "/api/overview/macro-strip",
    "/api/overview/trend-summary?window=7d&asset_kind=all",
    "/api/market/world-indices",
    "/api/stocks/market-movers",
    "/api/stocks/extended-hours",
    "/api/sector-rotation?timeframe=daily",
    "/api/earnings/calendar?days=7",
    "/api/earnings/results?days=5",
    "/api/forex/macro",
    "/api/options/gamma-exposure?symbol=SPY",
    "/api/options/overview",
    "/api/news/overview",
    "/api/traders/leaderboard?horizon_days=7&min_calls=5",
)


@dataclass
class _Response:
    status: int
    headers: list[tuple[bytes, bytes]]
    body: bytes
    at: float = field(default_factory=lambda: _now())

    @property
    def age(self) -> float:
        return _now() - self.at


class SavedResponsesMiddleware:
    """Pure ASGI middleware; see the module docstring.

    Add it last, so it wraps every other middleware: those then see the
    requests that really fetch something, and not the ones answered from here.
    """

    def __init__(self, app, routes: dict[str, Policy] = ROUTES):
        self.app = app
        self.routes = routes
        self._saved: OrderedDict[str, _Response] = OrderedDict()
        self._failed: dict[str, _Response] = {}
        self._running: dict[str, asyncio.Task] = {}
        self._last_used = _now()

    async def __call__(self, scope, receive, send):
        policy = self.routes.get(scope.get("path", ""))
        if (
            policy is None
            or scope["type"] != "http"
            or scope["method"] != "GET"
            or not self._authorized(scope)
        ):
            await self.app(scope, receive, send)
            return

        query = parse_qsl(scope.get("query_string", b"").decode("latin-1"))
        key = f"{scope['path']}?{urlencode(sorted(query))}"

        if _WARM_FLAG in scope:
            await self._warm(key, scope)
            return

        self._last_used = _now()
        await self._send(await self._answer(key, scope, policy), send)

    @staticmethod
    def _authorized(scope) -> bool:
        """Whether the request may see a saved response (see ``api_key_dep``)."""
        expected = getattr(scope["app"].state, "API_KEY", "")
        return not expected or expected.encode() == dict(scope["headers"]).get(
            b"x-api-key"
        )

    async def _answer(self, key: str, scope, policy: Policy) -> _Response:
        saved = self._saved.get(key)
        failed = self._failed.get(key)
        failed_recently = failed is not None and failed.age < _RETRY_AFTER

        if saved is not None and saved.age < policy.keep:
            self._saved.move_to_end(key)
            if saved.age >= policy.fresh and not failed_recently:
                self._refresh(key, scope)
            return saved
        if failed_recently:
            return failed
        # Shielded: a reader who leaves doesn't cancel it for the next one.
        return await asyncio.shield(self._refresh(key, scope))

    async def _warm(self, key: str, scope) -> None:
        idle = _now() - self._last_used > IDLE_AFTER
        due = scope[_WARM_FLAG] * (IDLE_FACTOR if idle else 1)
        saved = self._saved.get(key)
        failed = self._failed.get(key)
        # A minute of slack, so a pass that starts slightly early isn't skipped.
        if saved is not None and saved.age < due - _MINUTE:
            return
        if idle and failed is not None and failed.age < due - _MINUTE:
            return
        await self._refresh(key, scope)

    def _refresh(self, key: str, scope) -> asyncio.Task:
        """Fetch a new response, or join the fetch already under way."""
        task = self._running.get(key)
        if task is None:
            task = asyncio.create_task(self._fetch(key, scope))
            self._running[key] = task
            task.add_done_callback(lambda _: self._running.pop(key, None))
        return task

    async def _fetch(self, key: str, scope) -> _Response:
        try:
            response = await _call(self.app, scope)
        except Exception:
            logger.exception("[saved-responses] %s failed", key)
            response = _Response(
                500,
                [(b"content-type", b"application/json")],
                b'{"detail":"Internal Server Error"}',
            )

        if response.status == 200:
            self._failed.pop(key, None)
            self._saved[key] = response
            self._saved.move_to_end(key)
            while len(self._saved) > _MAX_ENTRIES:
                self._saved.popitem(last=False)
        elif response.status >= 500:
            if len(self._failed) >= _MAX_ENTRIES:
                self._failed.clear()
            self._failed[key] = response
        return response

    @staticmethod
    async def _send(response: _Response, send) -> None:
        age = str(int(response.age)).encode()
        await send(
            {
                "type": "http.response.start",
                "status": response.status,
                "headers": [*response.headers, (b"age", age)],
            }
        )
        await send({"type": "http.response.body", "body": response.body})


async def _call(app, scope) -> _Response:
    """Run one GET through ``app``, detached from the request that caused it."""
    status = 500
    headers: list[tuple[bytes, bytes]] = []
    body = bytearray()
    received = False

    async def receive():
        nonlocal received
        if received:
            await asyncio.Event().wait()  # the reader never disconnects
        received = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        nonlocal status, headers
        if message["type"] == "http.response.start":
            status, headers = message["status"], list(message["headers"])
        elif message["type"] == "http.response.body":
            body.extend(message.get("body", b""))

    await app({**scope, "state": dict(scope.get("state") or {})}, receive, send)
    return _Response(status, headers, bytes(body))


async def run_saved_response_refresh(app, interval: int = DEFAULT_INTERVAL) -> None:
    """Keep ``WARM_URLS`` at most ``interval`` seconds old, forever.

    One URL at a time, so a refresh never competes with itself for the Pi.
    """
    await asyncio.sleep(_WARM_START_DELAY)
    while True:
        started = _now()
        for url in WARM_URLS:
            path, _, query = url.partition("?")
            key = getattr(app.state, "API_KEY", "").encode()
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": path,
                "raw_path": path.encode(),
                "root_path": "",
                "query_string": query.encode(),
                "headers": [(b"host", b"localhost"), (b"x-api-key", key)],
                "client": None,
                "server": None,
                _WARM_FLAG: interval,
            }
            try:
                await app(scope, None, None)
            except Exception as exc:
                logger.warning("[saved-responses] refreshing %s failed: %r", url, exc)
        # A source that failed is reported on its own by the source monitor.
        MONITOR.ok("saved-responses", round((_now() - started) * 1000))
        await asyncio.sleep(max(interval - (_now() - started), _MINUTE))

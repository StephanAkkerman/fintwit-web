"""Tests for the record of what each job and data source is doing."""

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest

from app.api import main
from app.api.main import app
from app.runtime import ibkr_flex_sync
from app.runtime.ibkr_flex_sync import FlexSyncState, retry_delay, run_ibkr_flex_sync
from app.runtime.monitor import Monitor, SourceMonitorMiddleware
from app.services.ibkr_flex import FlexError

NOW = datetime(2026, 12, 31, 16, 0, tzinfo=timezone.utc)
HEADERS = {"X-API-Key": "test-api-key"}
SOURCE = "/api/fx/rates"


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now

    def advance(self, **delta):
        self.now += timedelta(**delta)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def monitor(clock):
    return Monitor(now=clock)


@pytest.fixture
async def running():
    task = asyncio.create_task(asyncio.sleep(3600))
    yield task
    task.cancel()


def _source(monitor, path=SOURCE):
    return next(row for row in monitor.sources() if row["key"] == path)


async def test_job_goes_from_starting_to_ok_to_overdue(monitor, clock, running):
    monitor.track("job", "Job", running, interval=600)
    assert monitor.jobs()[0]["state"] == "starting"

    monitor.ok("job")
    assert monitor.jobs()[0]["state"] == "ok"

    clock.advance(seconds=600 * 2 + 601)
    assert monitor.jobs()[0]["state"] == "stale"


async def test_failure_keeps_the_first_error_until_it_works(monitor, clock, running):
    monitor.track("job", "Job", running, interval=600)
    monitor.ok("job")
    clock.advance(minutes=5)
    monitor.fail("job", ValueError("token expired"))
    clock.advance(minutes=5)
    monitor.fail("job", "locked out")

    row = monitor.jobs()[0]
    assert row["state"] == "failing"
    assert row["failures"] == 2
    assert row["first_error"] == "ValueError: token expired"
    assert row["last_error"] == "locked out"
    assert row["failing_since"] == (NOW + timedelta(minutes=5)).isoformat()
    assert row["last_success"] == NOW.isoformat()

    monitor.ok("job")
    row = monitor.jobs()[0]
    assert (row["state"], row["failures"], row["first_error"]) == ("ok", 0, None)


async def test_ended_and_disabled_jobs(monitor):
    ended = asyncio.create_task(asyncio.sleep(0))
    await ended
    monitor.track("ended", "Ended", ended, interval=60)
    monitor.track("off", "Off", None, interval=60)

    assert [row["state"] for row in monitor.jobs()] == ["stopped", "off"]


async def test_record_survives_a_restart(monitor, clock, running, tmp_path):
    path = tmp_path / "state" / "monitor.json"
    monitor.load(path)
    monitor.ok("job")
    monitor.save()

    clock.advance(days=2)
    restarted = Monitor(now=clock)
    restarted.load(path)
    restarted.track("job", "Job", running, interval=600)

    row = restarted.jobs()[0]
    assert row["last_success"] == NOW.isoformat()
    # It was down for two days; the job itself is not overdue yet.
    assert row["state"] == "ok"


def test_corrupt_record_starts_fresh(monitor, tmp_path):
    path = tmp_path / "monitor.json"
    path.write_text("{not json")
    monitor.load(path)

    assert _source(monitor)["state"] == "unknown"


def test_unwritable_record_does_not_raise(monitor, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monitor._path = blocker / "monitor.json"
    monitor.save()


@pytest.mark.parametrize(
    ("status", "state"),
    [(200, "ok"), (503, "failing"), (401, "unknown"), (422, "unknown")],
)
async def test_middleware_records_the_answer(monitor, status, state):
    async def endpoint(scope, receive, send):
        await send({"type": "http.response.start", "status": status, "headers": []})

    sent = AsyncMock()
    scope = {"type": "http", "method": "GET", "path": SOURCE}
    await SourceMonitorMiddleware(endpoint, monitor)(scope, None, sent)

    assert _source(monitor)["state"] == state
    sent.assert_awaited_once()


async def test_status_endpoint_and_problem_count(
    async_client, monitor, running, monkeypatch
):
    monitor.track("job", "Job", running, interval=600)
    monitor.fail("job", "broken")
    monkeypatch.setattr(main, "MONITOR", monitor)
    monkeypatch.setitem(main.STREAM_STATUS, "state", "auth_failed")
    monkeypatch.setitem(main.STREAM_STATUS, "detail", "X answered HTTP 401")

    body = (await async_client.get("/api/system/status", headers=HEADERS)).json()

    assert [row["key"] for row in body["jobs"]] == ["x-stream", "job"]
    assert body["jobs"][0]["last_error"] == "X answered HTTP 401"
    assert len(body["sources"]) == len(monitor.sources())
    assert main._problem_count() == 2


def test_every_source_is_a_real_endpoint():
    paths = app.openapi()["paths"]

    assert [p for p in main.MONITOR.sources() if "get" not in paths[p["key"]]] == []


def test_refused_flex_request_backs_off_up_to_a_day():
    refused = FlexError("locked out", "1025")

    assert [retry_delay(refused, n) for n in (1, 2, 3, 9)] == [
        3600,
        7200,
        14400,
        86400,
    ]
    assert retry_delay(FlexError("busy", "1019"), 0) == 900
    assert retry_delay(OSError("network"), 0) == 900


async def test_flex_worker_waits_longer_after_each_refusal(monkeypatch):
    sleeps = []

    async def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 3:
            raise asyncio.CancelledError

    monkeypatch.setattr(ibkr_flex_sync.asyncio, "sleep", sleep)
    monkeypatch.setattr(
        ibkr_flex_sync,
        "fetch_statement",
        AsyncMock(side_effect=FlexError("Token has expired", "1012")),
    )
    monkeypatch.setattr(ibkr_flex_sync, "MONITOR", Monitor())
    state = FlexSyncState(interval=21600)

    with pytest.raises(asyncio.CancelledError):
        await run_ibkr_flex_sync(None, "token", "query", state)

    assert sleeps == [3600, 7200, 14400]
    assert state.as_dict()["next_attempt"] is not None

"""Tests for serving slow endpoints from their last good response."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from app.runtime import saved_responses
from app.runtime.saved_responses import (
    ROUTES,
    WARM_URLS,
    Policy,
    SavedResponsesMiddleware,
    run_saved_response_refresh,
)

pytestmark = pytest.mark.asyncio


class Upstream:
    def __init__(self):
        self.calls = 0
        self.down = False
        self.gate: asyncio.Event | None = None


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = 1000.0

    monkeypatch.setattr(saved_responses, "_now", lambda: Clock.now)
    return Clock


@pytest.fixture
def upstream():
    return Upstream()


@pytest.fixture
def app(upstream):
    app = FastAPI()
    app.add_middleware(
        SavedResponsesMiddleware, routes={"/slow": Policy(fresh=60, keep=3600)}
    )

    @app.get("/slow")
    async def slow(q: str = ""):
        upstream.calls += 1
        call = upstream.calls
        if upstream.gate is not None:
            await upstream.gate.wait()
        if upstream.down:
            raise HTTPException(status_code=503, detail="down")
        return {"call": call, "q": q}

    return app


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def _settle():
    for _ in range(20):
        await asyncio.sleep(0)


async def test_fresh_response_is_reused(client, upstream, clock):
    assert (await client.get("/slow")).json()["call"] == 1
    clock.now += 59
    again = await client.get("/slow")
    assert again.json()["call"] == 1
    assert again.headers["age"] == "59"


async def test_aged_response_is_served_while_a_new_one_is_fetched(
    client, upstream, clock
):
    await client.get("/slow")
    clock.now += 61
    upstream.gate = asyncio.Event()

    # Answers although the upstream hasn't, and only one fetch is started.
    assert (await client.get("/slow")).json()["call"] == 1
    assert (await client.get("/slow")).json()["call"] == 1
    upstream.gate.set()
    await _settle()

    assert upstream.calls == 2
    assert (await client.get("/slow")).json()["call"] == 2


async def test_last_good_response_stands_in_until_it_is_too_old(
    client, upstream, clock
):
    await client.get("/slow")
    upstream.down = True
    clock.now += 1800
    assert (await client.get("/slow")).status_code == 200
    await _settle()
    clock.now += 1801
    assert (await client.get("/slow")).status_code == 503


async def test_failure_is_repeated_briefly_then_retried(client, upstream, clock):
    upstream.down = True
    assert (await client.get("/slow")).status_code == 503
    assert (await client.get("/slow")).status_code == 503
    assert upstream.calls == 1

    upstream.down = False
    clock.now += 61
    assert (await client.get("/slow")).status_code == 200


async def test_each_query_is_saved_separately(client, upstream):
    assert (await client.get("/slow?q=a")).json()["q"] == "a"
    assert (await client.get("/slow?q=b")).json()["q"] == "b"
    assert (await client.get("/slow?q=a")).json() == {"call": 1, "q": "a"}


async def test_simultaneous_requests_share_one_fetch(client, upstream):
    upstream.gate = asyncio.Event()
    requests = [asyncio.create_task(client.get("/slow")) for _ in range(5)]
    await _settle()
    upstream.gate.set()
    assert {r.json()["call"] for r in await asyncio.gather(*requests)} == {1}


async def test_saved_response_still_needs_the_api_key(app, client, upstream):
    app.state.API_KEY = "secret"
    good = {"X-API-Key": "secret"}
    await client.get("/slow", headers=good)
    await client.get("/slow", headers=good)
    assert upstream.calls == 1
    # Passed on, for the route's own check to refuse.
    await client.get("/slow", headers={"X-API-Key": "wrong"})
    assert upstream.calls == 2


async def test_worker_fetches_before_anyone_asks(app, client, upstream, monkeypatch):
    monkeypatch.setattr(saved_responses, "WARM_URLS", ("/slow?q=warm",))
    monkeypatch.setattr(saved_responses, "_WARM_START_DELAY", 0)
    worker = asyncio.create_task(run_saved_response_refresh(app))
    await _settle()
    worker.cancel()
    assert upstream.calls == 1
    assert (await client.get("/slow?q=warm")).json() == {"call": 1, "q": "warm"}


async def test_routes_exist_and_warm_urls_are_saved():
    from app.api.main import app as real_app

    # `url_path_for` needs names; the schema lists every path, routers included.
    paths = set(real_app.openapi()["paths"])
    assert set(ROUTES) <= paths
    assert {url.partition("?")[0] for url in WARM_URLS} <= set(ROUTES)


async def test_monitor_only_sees_requests_that_fetch():
    from app.api.main import app as real_app
    from app.runtime.monitor import SourceMonitorMiddleware

    # Starlette puts the middleware added last first in the list.
    order = [m.cls for m in real_app.user_middleware]
    assert order.index(SavedResponsesMiddleware) < order.index(SourceMonitorMiddleware)

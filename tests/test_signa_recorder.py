from datetime import datetime, timezone

import pytest

import app.api.main as main
import app.runtime.signa_recorder as recorder

HEADERS = {"X-API-Key": "test-api-key"}

# Monday 2026-12-21: 15:00 UTC is during the session, 23:00 UTC is after it.
OPEN = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)
AFTER_CLOSE = datetime(2026, 12, 21, 21, 30, tzinfo=timezone.utc)
EVENING = datetime(2026, 12, 21, 23, 0, tzinfo=timezone.utc)
SATURDAY = datetime(2026, 12, 19, 15, 0, tzinfo=timezone.utc)


class FakeClient:
    """Answers Signa tool calls with canned payloads and counts them."""

    def __init__(self, raw_ids=("e1", "e2")):
        self.calls: list[tuple[str, dict]] = []
        self.raw_ids = raw_ids

    async def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        if name == "scan_symbols":
            direction = arguments["direction"]
            ticker = {"BULLISH": "AAPL", "BEARISH": "CCL", "NEUTRAL": "KO"}[direction]
            return {
                "count": 1,
                "results": [
                    {"ticker": ticker, "score": 60, "reasons": ["Low Volatility"]}
                ],
            }
        if name == "get_raw_flow":
            return {
                "events": [
                    {"id": i, "symbol": "nvda", "premium_size": 300000}
                    for i in self.raw_ids
                ]
            }
        if name == "get_options_flow":
            return {
                "flow": [
                    {
                        "ticker": "TSLA",
                        "type": "call",
                        "strike": 500,
                        "expiry": "2027-01-15",
                        "alert_rule": "RepeatedHits",
                        "start_time": 1,
                        "volume": 10,
                    }
                ]
            }
        if name == "get_curated_flow":
            return {"events": []}
        return None


def test_market_open_window():
    assert recorder._market_open(OPEN)
    assert recorder._market_open(AFTER_CLOSE)  # last pass after the bell
    assert not recorder._market_open(EVENING)
    assert not recorder._market_open(SATURDAY)


@pytest.mark.asyncio
async def test_records_scans_once_per_session_and_flow_while_open(
    signa_record_repo,
):
    client = FakeClient()

    first = await recorder.record_once(signa_record_repo, now=OPEN, client=client)
    assert first == {"scan": 3, "raw_flow": 2, "options_flow": 1, "curated_flow": 0}

    second = await recorder.record_once(signa_record_repo, now=OPEN, client=client)
    # Scans are not fetched again for the same session; flow repeats are not new.
    assert second == {"raw_flow": 0, "options_flow": 0, "curated_flow": 0}
    assert sum(name == "scan_symbols" for name, _ in client.calls) == 3

    rows = await signa_record_repo.list_records(kind="scan")
    assert {r["symbol"] for r in rows} == {"AAPL", "CCL", "KO"}
    assert rows[0]["session_date"] == "2026-12-21"
    assert rows[0]["payload"]["scan_direction"] == "BULLISH"

    raw = await signa_record_repo.list_records(kind="raw_flow", symbol="NVDA")
    assert [r["record_key"] for r in raw] == ["e1", "e2"]


@pytest.mark.asyncio
async def test_options_flow_alert_keeps_one_row_as_volume_grows(signa_record_repo):
    session = "2026-12-21"
    alert = FakeClient()
    payload = await alert.call_tool("get_options_flow", {})
    await signa_record_repo.upsert_many(
        "options_flow", recorder.options_flow_records(payload, session)
    )
    payload["flow"][0]["volume"] = 99
    new = await signa_record_repo.upsert_many(
        "options_flow", recorder.options_flow_records(payload, session)
    )

    rows = await signa_record_repo.list_records(kind="options_flow")
    assert new == 0
    assert len(rows) == 1
    assert rows[0]["payload"]["volume"] == 99


@pytest.mark.asyncio
async def test_no_flow_calls_outside_market_hours(signa_record_repo):
    client = FakeClient()
    result = await recorder.record_once(signa_record_repo, now=SATURDAY, client=client)

    # Saturday files under Friday's session, whose scans are not stored yet.
    assert result == {"scan": 3}
    assert {name for name, _ in client.calls} == {"scan_symbols"}
    rows = await signa_record_repo.list_records()
    assert rows[0]["session_date"] == "2026-12-18"


@pytest.mark.asyncio
async def test_failed_call_stores_nothing(signa_record_repo):
    class Down:
        async def call_tool(self, name, arguments=None):
            return None

    result = await recorder.record_once(signa_record_repo, now=OPEN, client=Down())
    assert result == {"scan": 0, "raw_flow": 0, "options_flow": 0, "curated_flow": 0}
    assert await signa_record_repo.list_records() == []


@pytest.mark.asyncio
async def test_records_endpoint_pages_by_id(
    async_client, signa_record_repo, monkeypatch
):
    monkeypatch.setattr(main, "SIGNA_RECORD_REPO", signa_record_repo)
    await recorder.record_once(signa_record_repo, now=OPEN, client=FakeClient())

    first = await async_client.get(
        "/api/signa/records",
        params={"kind": "raw_flow", "limit": 1, "since": "2026-12-21"},
        headers=HEADERS,
    )
    assert first.status_code == 200
    page = first.json()
    assert [r["record_key"] for r in page] == ["e1"]

    rest = await async_client.get(
        "/api/signa/records",
        params={"kind": "raw_flow", "after_id": page[-1]["id"]},
        headers=HEADERS,
    )
    assert [r["record_key"] for r in rest.json()] == ["e2"]

    bad = await async_client.get(
        "/api/signa/records", params={"kind": "nope"}, headers=HEADERS
    )
    assert bad.status_code == 422

from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import SAMPLE_TWEETS


@pytest.mark.asyncio
async def test_upsert_many_inserts_returns_count(tweet_repo):
    count = await tweet_repo.upsert_many(SAMPLE_TWEETS)
    assert count == len(SAMPLE_TWEETS)


@pytest.mark.asyncio
async def test_upsert_many_empty_list_returns_zero(tweet_repo):
    count = await tweet_repo.upsert_many([])
    assert count == 0


@pytest.mark.asyncio
async def test_upsert_many_updates_text_on_conflict(tweet_repo):
    await tweet_repo.upsert_many([SAMPLE_TWEETS[0]])
    updated = {**SAMPLE_TWEETS[0], "text": "Updated text"}
    count = await tweet_repo.upsert_many([updated])
    assert count == 1
    rows = await tweet_repo.latest()
    assert rows[0]["text"] == "Updated text"


@pytest.mark.asyncio
async def test_upsert_many_updates_assets_on_conflict(tweet_repo):
    await tweet_repo.upsert_many([SAMPLE_TWEETS[0]])
    new_assets = [{"symbol": "AAPL", "kind": "EQUITY", "financials": None}]
    updated = {**SAMPLE_TWEETS[0], "assets": new_assets}
    await tweet_repo.upsert_many([updated])
    rows = await tweet_repo.latest()
    assert rows[0]["assets"] == new_assets


@pytest.mark.asyncio
async def test_upsert_many_ignores_unknown_payload_keys(tweet_repo):
    payload = {**SAMPLE_TWEETS[0], "is_update": False}

    count = await tweet_repo.upsert_many([payload])

    assert count == 1
    row = await tweet_repo.by_id(SAMPLE_TWEETS[0]["id"])
    assert row is not None
    assert row["text"] == SAMPLE_TWEETS[0]["text"]


@pytest.mark.asyncio
async def test_upsert_many_persists_sentiment_fields(tweet_repo):
    payload = {
        **SAMPLE_TWEETS[0],
        "sentiment_label": "BULLISH",
        "sentiment_emoji": "🐂",
        "sentiment_score": 0.975,
        "quoted_sentiment_label": "BEARISH",
        "quoted_sentiment_emoji": "🐻",
        "quoted_sentiment_score": 0.812,
    }

    await tweet_repo.upsert_many([payload])
    row = await tweet_repo.by_id(SAMPLE_TWEETS[0]["id"])

    assert row is not None
    assert row["sentiment_label"] == "BULLISH"
    assert row["sentiment_emoji"] == "🐂"
    assert row["sentiment_score"] == pytest.approx(0.975)
    assert row["quoted_sentiment_label"] == "BEARISH"
    assert row["quoted_sentiment_emoji"] == "🐻"
    assert row["quoted_sentiment_score"] == pytest.approx(0.812)


@pytest.mark.asyncio
async def test_upsert_many_persists_subscriber_only_flag(tweet_repo):
    payload = {
        **SAMPLE_TWEETS[0],
        "is_subscriber_only": True,
    }

    await tweet_repo.upsert_many([payload])
    row = await tweet_repo.by_id(SAMPLE_TWEETS[0]["id"])

    assert row is not None
    assert row["is_subscriber_only"] is True


@pytest.mark.asyncio
async def test_upsert_many_persists_options_intent_fields(tweet_repo):
    payload = {
        **SAMPLE_TWEETS[0],
        "is_options_tweet": True,
        "options_context": {
            "classification": "OPTIONS",
            "score": 6,
            "confidence": "medium",
            "side": "CALL",
            "contract_count": 1,
            "contracts": [
                {
                    "symbol": "TSLA",
                    "right": "CALL",
                    "strike": 390.0,
                    "expiry": "AUG",
                    "notional_usd": None,
                    "source": "compact",
                }
            ],
            "keyword_hits": ["flow"],
            "cashtags": ["TSLA"],
        },
    }

    await tweet_repo.upsert_many([payload])
    row = await tweet_repo.by_id(SAMPLE_TWEETS[0]["id"])

    assert row is not None
    assert row["is_options_tweet"] is True
    assert row["options_context"] is not None
    assert row["options_context"]["classification"] == "OPTIONS"
    assert row["options_context"]["contracts"][0]["symbol"] == "TSLA"


@pytest.mark.asyncio
async def test_upsert_many_persists_quoted_tweet_payload(tweet_repo):
    payload = {
        **SAMPLE_TWEETS[0],
        "quoted_tweet": {
            "id": 555,
            "text": "Quoted tweet body",
            "user_name": "Quoted User",
            "user_screen_name": "quoteduser",
            "user_img": "https://example.com/quoted-avatar.jpg",
            "url": "https://x.com/quoteduser/status/555",
            "created_at": "2026-04-09T07:00:00Z",
            "media": [{"url": "https://example.com/quoted.jpg", "type": "photo"}],
            "tickers": ["TSLA"],
            "hashtags": ["EV"],
            "title": "Quoted title",
            "media_types": ["photo"],
            "likes": 4,
            "retweets": 1,
            "replies": 2,
            "views": 99,
        },
    }

    await tweet_repo.upsert_many([payload])
    row = await tweet_repo.by_id(SAMPLE_TWEETS[0]["id"])

    assert row is not None
    assert row["quoted_tweet"] is not None
    assert row["quoted_tweet"]["id"] == 555
    assert row["quoted_tweet"]["user_name"] == "Quoted User"
    assert row["quoted_tweet"]["media"][0]["url"] == "https://example.com/quoted.jpg"


@pytest.mark.asyncio
async def test_latest_returns_results_ordered_desc_by_id(tweet_repo):
    await tweet_repo.upsert_many(SAMPLE_TWEETS)
    rows = await tweet_repo.latest()
    ids = [r["id"] for r in rows]
    assert ids == sorted(ids, reverse=True)


@pytest.mark.asyncio
async def test_latest_respects_limit(tweet_repo):
    await tweet_repo.upsert_many(SAMPLE_TWEETS)
    rows = await tweet_repo.latest(limit=2)
    assert len(rows) == 2


@pytest.mark.asyncio
async def test_latest_options_only_filters_non_options_rows(tweet_repo):
    normal = {**SAMPLE_TWEETS[0], "id": 3101, "is_options_tweet": False}
    options = {
        **SAMPLE_TWEETS[1],
        "id": 3102,
        "is_options_tweet": True,
        "options_context": {
            "classification": "OPTIONS",
            "score": 6,
            "confidence": "medium",
            "side": "CALL",
            "contract_count": 1,
            "contracts": [
                {
                    "symbol": "TSLA",
                    "right": "CALL",
                    "strike": 250.0,
                    "expiry": "AUG",
                    "notional_usd": None,
                    "source": "compact",
                }
            ],
            "keyword_hits": ["flow"],
            "cashtags": ["TSLA"],
        },
    }

    await tweet_repo.upsert_many([normal, options])

    rows = await tweet_repo.latest(options_only=True)
    assert len(rows) == 1
    assert rows[0]["id"] == 3102
    assert rows[0]["is_options_tweet"] is True


@pytest.mark.asyncio
async def test_latest_since_hours_filters_old_rows(tweet_repo):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    recent = {**SAMPLE_TWEETS[0], "id": 4101, "created_at": now - timedelta(hours=3)}
    stale = {**SAMPLE_TWEETS[1], "id": 4102, "created_at": now - timedelta(hours=30)}

    await tweet_repo.upsert_many([recent, stale])

    rows = await tweet_repo.latest(since_hours=24)
    ids = [row["id"] for row in rows]
    assert 4101 in ids
    assert 4102 not in ids


@pytest.mark.asyncio
async def test_latest_returns_all_expected_fields(tweet_repo):
    await tweet_repo.upsert_many([SAMPLE_TWEETS[0]])
    rows = await tweet_repo.latest()
    row = rows[0]
    expected_keys = {
        "id",
        "text",
        "user_name",
        "user_screen_name",
        "user_img",
        "url",
        "media",
        "tickers",
        "hashtags",
        "title",
        "media_types",
        "assets",
        "is_subscriber_only",
        "is_options_tweet",
        "options_context",
    }
    assert expected_keys.issubset(row.keys())


@pytest.mark.asyncio
async def test_latest_preserves_assets(tweet_repo):
    await tweet_repo.upsert_many([SAMPLE_TWEETS[0]])
    rows = await tweet_repo.latest()
    assert rows[0]["assets"] == SAMPLE_TWEETS[0]["assets"]


@pytest.mark.asyncio
async def test_latest_preserves_media_and_tickers(tweet_repo):
    await tweet_repo.upsert_many([SAMPLE_TWEETS[1]])
    rows = await tweet_repo.latest()
    assert rows[0]["media"] == SAMPLE_TWEETS[1]["media"]
    assert rows[0]["tickers"] == SAMPLE_TWEETS[1]["tickers"]


@pytest.mark.asyncio
async def test_latest_serializes_naive_created_at_as_utc(tweet_repo):
    payload = {
        **SAMPLE_TWEETS[0],
        "id": 424242,
        "created_at": datetime(2026, 4, 8, 20, 50, 0),
    }

    await tweet_repo.upsert_many([payload])
    row = await tweet_repo.by_id(424242)

    assert row is not None
    assert row["created_at"] == "2026-04-08T20:50:00+00:00"


@pytest.mark.asyncio
async def test_latest_empty_db_returns_empty_list(tweet_repo):
    rows = await tweet_repo.latest()
    assert rows == []


@pytest.mark.asyncio
async def test_by_id_returns_row_when_present(tweet_repo):
    await tweet_repo.upsert_many([SAMPLE_TWEETS[0]])
    row = await tweet_repo.by_id(1001)
    assert row is not None
    assert row["id"] == 1001


@pytest.mark.asyncio
async def test_update_fields_updates_engagement_without_replacing_content(tweet_repo):
    original = {
        **SAMPLE_TWEETS[0],
        "replies": 1,
        "likes": 10,
        "views": 100,
        "retweets": 2,
    }
    await tweet_repo.upsert_many([original])

    updated = await tweet_repo.update_fields(1001, {"likes": 42, "views": 999})

    assert updated is not None
    assert updated["likes"] == 42
    assert updated["views"] == 999
    assert updated["text"] == original["text"]
    assert updated["tickers"] == original["tickers"]


@pytest.mark.asyncio
async def test_update_fields_returns_none_for_missing_row(tweet_repo):
    updated = await tweet_repo.update_fields(999999, {"likes": 1})
    assert updated is None


@pytest.mark.asyncio
async def test_since_id_excludes_boundary_id(tweet_repo):
    await tweet_repo.upsert_many(SAMPLE_TWEETS)
    rows = await tweet_repo.since_id(since=1001)
    ids = [r["id"] for r in rows]
    assert 1001 not in ids
    assert 1002 in ids
    assert 1003 in ids


@pytest.mark.asyncio
async def test_since_id_returns_ascending_order(tweet_repo):
    await tweet_repo.upsert_many(SAMPLE_TWEETS)
    rows = await tweet_repo.since_id(since=1000)
    ids = [r["id"] for r in rows]
    assert ids == sorted(ids)


@pytest.mark.asyncio
async def test_since_id_respects_limit(tweet_repo):
    await tweet_repo.upsert_many(SAMPLE_TWEETS)
    rows = await tweet_repo.since_id(since=1000, limit=1)
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_since_id_no_results_when_since_is_max(tweet_repo):
    await tweet_repo.upsert_many(SAMPLE_TWEETS)
    rows = await tweet_repo.since_id(since=9999)
    assert rows == []


@pytest.mark.asyncio
async def test_portfolio_repo_create_and_list_positions(portfolio_repo):
    created = await portfolio_repo.create_position(
        {
            "broker": "IBKR",
            "symbol": "AAPL",
            "quantity": 10,
            "avg_cost": 150,
            "currency": "USD",
            "notes": "Core holding",
            "is_active": True,
        }
    )

    assert created["id"] > 0
    assert created["symbol"] == "AAPL"

    rows = await portfolio_repo.list_positions()
    assert len(rows) == 1
    assert rows[0]["symbol"] == "AAPL"


@pytest.mark.asyncio
async def test_portfolio_repo_update_and_delete_position(portfolio_repo):
    created = await portfolio_repo.create_position(
        {
            "broker": "IBKR",
            "symbol": "MSFT",
            "quantity": 5,
            "avg_cost": 300,
            "currency": "USD",
            "is_active": True,
        }
    )

    updated = await portfolio_repo.update_position(
        created["id"], {"quantity": 8, "is_active": False}
    )

    assert updated is not None
    assert updated["quantity"] == 8
    assert updated["is_active"] is False

    active_rows = await portfolio_repo.list_positions(active_only=True)
    assert active_rows == []

    deleted = await portfolio_repo.delete_position(created["id"])
    assert deleted is True
    assert await portfolio_repo.by_id(created["id"]) is None


@pytest.mark.asyncio
async def test_ticker_sentiment_round_trips(tweet_repo):
    # The per-ticker scores have to survive the DB: trader calls are extracted
    # from stored rows on the backfill path, not just from the live stream.
    tweet = {**SAMPLE_TWEETS[0], "ticker_sentiment": {"NVDA": 0.91, "INTC": -0.88}}
    await tweet_repo.upsert_many([tweet])

    rows = await tweet_repo.latest()
    assert rows[0]["ticker_sentiment"] == {"NVDA": 0.91, "INTC": -0.88}


@pytest.mark.asyncio
async def test_ticker_sentiment_defaults_to_null(tweet_repo):
    await tweet_repo.upsert_many([SAMPLE_TWEETS[0]])

    rows = await tweet_repo.latest()
    assert rows[0]["ticker_sentiment"] is None


@pytest.mark.asyncio
async def test_gamma_exposure_repo_add_and_latest_snapshot(gamma_exposure_repo):
    stored = await gamma_exposure_repo.add_snapshot(
        {
            "symbol": "spy",
            "spot_price": 500.0,
            "net_gex": -1.2e9,
            "call_gex": 3.0e9,
            "put_gex": -4.2e9,
            "flip_point": 505.0,
            "regime": "negative",
        }
    )

    assert stored["id"] > 0
    assert stored["symbol"] == "SPY"
    assert stored["regime"] == "negative"

    latest = await gamma_exposure_repo.latest_snapshot(symbol="SPY")
    assert latest is not None
    assert latest["net_gex"] == -1.2e9
    assert latest["flip_point"] == 505.0


@pytest.mark.asyncio
async def test_gamma_exposure_repo_list_snapshots_oldest_first(gamma_exposure_repo):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    await gamma_exposure_repo.add_snapshot(
        {
            "symbol": "SPY",
            "captured_at": now - timedelta(hours=2),
            "spot_price": 495.0,
            "net_gex": 1.0e9,
            "regime": "positive",
        }
    )
    await gamma_exposure_repo.add_snapshot(
        {
            "symbol": "SPY",
            "captured_at": now,
            "spot_price": 500.0,
            "net_gex": -1.0e9,
            "regime": "negative",
        }
    )

    points = await gamma_exposure_repo.list_snapshots(symbol="SPY")
    assert len(points) == 2
    assert points[0]["regime"] == "positive"
    assert points[1]["regime"] == "negative"


@pytest.mark.asyncio
async def test_gamma_exposure_repo_prune_drops_stale_snapshots(gamma_exposure_repo):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    await gamma_exposure_repo.add_snapshot(
        {
            "symbol": "SPY",
            "captured_at": now - timedelta(days=200),
            "spot_price": 480.0,
            "net_gex": 1.0,
            "regime": "positive",
        }
    )
    await gamma_exposure_repo.add_snapshot(
        {
            "symbol": "SPY",
            "captured_at": now,
            "spot_price": 500.0,
            "net_gex": 1.0,
            "regime": "positive",
        }
    )

    pruned = await gamma_exposure_repo.prune(symbol="SPY", keep_days=180)
    assert pruned == 1

    remaining = await gamma_exposure_repo.list_snapshots(symbol="SPY")
    assert len(remaining) == 1
    assert remaining[0]["spot_price"] == 500.0


@pytest.mark.asyncio
async def test_first_existing_returns_oldest_stored_version(tweet_repo):
    await tweet_repo.upsert_many(SAMPLE_TWEETS)
    ids = sorted(t["id"] for t in SAMPLE_TWEETS)

    row = await tweet_repo.first_existing([999_999, *reversed(ids)])

    assert row is not None
    assert row["id"] == ids[0]
    assert await tweet_repo.first_existing([999_999]) is None
    assert await tweet_repo.first_existing([]) is None


@pytest.mark.asyncio
async def test_upsert_many_persists_edited_at(tweet_repo):
    edited_at = datetime(2026, 10, 10, 12, 30, tzinfo=timezone.utc)
    await tweet_repo.upsert_many([{**SAMPLE_TWEETS[0], "edited_at": edited_at}])

    row = await tweet_repo.by_id(SAMPLE_TWEETS[0]["id"])

    assert row["edited_at"] == "2026-10-10T12:30:00+00:00"


@pytest.mark.asyncio
@pytest.mark.parametrize("options_only", [False, True])
async def test_window_pages_never_read_older_tweets(options_only):
    """The last page of a window used to walk every tweet ever stored."""
    from sqlalchemy import event
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.infra.db import create_engine, init_db
    from app.infra.repos import TweetRepo

    engine = create_engine("sqlite+aiosqlite:///:memory:")
    await init_db(engine)
    queries = []

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def record(_conn, _cursor, statement, parameters, *_):
        queries.append((statement, parameters))

    repo = TweetRepo(async_sessionmaker(engine, expire_on_commit=False))
    await repo.latest(200, before_id=5000, options_only=options_only, since_hours=24)

    statement, parameters = queries[-1]
    async with engine.connect() as c:
        plan = await c.exec_driver_sql(f"EXPLAIN QUERY PLAN {statement}", parameters)
        steps = [row[3] for row in plan]
    await engine.dispose()

    assert any("ix_tweets_created_at (created_at>?)" in step for step in steps)
    assert not any("SCAN tweets" in s or "rowid<?" in s for s in steps)

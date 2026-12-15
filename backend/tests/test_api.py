"""API + business-logic tests. Run from backend/:  python -m pytest -q

Uses a throwaway SQLite DB (or an empty PostgreSQL DB via TEST_DATABASE_URL)
and a fixed-price fake provider so results are deterministic.
"""
import os
import tempfile
from decimal import Decimal

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["ALERT_CHECK_INTERVAL"] = "0"
os.environ["DEFAULT_WATCHLIST"] = "AAPL"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.alerts import is_triggered  # noqa: E402
from app.services.market_data import (  # noqa: E402
    MarketDataProvider,
    MarketDataService,
    ProviderError,
    SymbolNotFoundError,
    get_market,
)
from app.services.portfolio import position_metrics  # noqa: E402
from app.services.sentiment import analyze_headlines, score_headline  # noqa: E402


class FakeProvider(MarketDataProvider):
    name = "fake"
    prices = {"AAPL": 100.0, "MSFT": 400.0}
    news = ["AAPL shares surge on record profit", "AAPL faces lawsuit"]

    def quote(self, symbol):
        if symbol not in self.prices:
            raise SymbolNotFoundError(symbol)
        return {"price": self.prices[symbol], "prev_close": 95.0, "open": 96, "high": 101, "low": 94,
                "volume": 1, "timestamp": 0}

    def daily_candles(self, symbol, days):
        return [{"time": f"2026-01-{i + 1:02d}", "open": 10 + i, "high": 12 + i, "low": 9 + i,
                 "close": 11 + i, "volume": 100} for i in range(min(days, 28))]

    def news_headlines(self, symbol, limit):
        return self.news[:limit]


class DownProvider(FakeProvider):
    name = "down"

    def quote(self, symbol):
        raise ProviderError("down: rate limited")


fake_market = MarketDataService([FakeProvider()])


@pytest.fixture(scope="module")
def client():
    app.dependency_overrides[get_market] = lambda: fake_market
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------- pure logic

def test_quote_change_percent_is_computed_server_side():
    q = fake_market.get_quote("AAPL")
    assert q["change"] == 5.0
    assert q["change_percent"] == pytest.approx(5.2632, abs=1e-4)


def test_provider_chain_falls_back_but_not_on_unknown_symbol():
    svc = MarketDataService([DownProvider(), FakeProvider()])
    assert svc.get_quote("AAPL")["source"] == "fake"
    with pytest.raises(SymbolNotFoundError):
        svc.get_quote("ZZZZ")


def test_failing_provider_is_skipped_during_cooldown():
    class CountingDown(DownProvider):
        calls = 0

        def quote(self, symbol):
            CountingDown.calls += 1
            raise ProviderError("down: rate limited")

    svc = MarketDataService([CountingDown(), FakeProvider()])
    svc.get_quote("AAPL")
    svc.cache = type(svc.cache)()  # force a second upstream lookup
    assert svc.get_quote("AAPL")["source"] == "fake"
    assert CountingDown.calls == 1


def test_alert_trigger_rules():
    assert is_triggered("below", 100, 99.5)
    assert is_triggered("below", 100, 100)
    assert not is_triggered("below", 100, 100.01)
    assert is_triggered("above", 100, 101)
    assert not is_triggered("above", 100, 99)


def test_position_metrics():
    m = position_metrics(Decimal("10"), Decimal("80"), Decimal("100"))
    assert m == {"cost_basis": 800.0, "market_value": 1000.0, "pnl": 200.0, "pnl_percent": 25.0}


def test_sentiment_scoring_and_negation():
    assert score_headline("Shares surge to record high") == 3
    assert score_headline("Company faces lawsuit, shares drop") == -2
    assert score_headline("Analysts say stock will not fall") == 1
    assert analyze_headlines("X", ["stock plunges", "weak guidance"])["label"] == "Bearish"
    assert analyze_headlines("X", ["stock surges"])["label"] == "Bullish"


# ---------------------------------------------------------------- API

def test_watchlist_crud_and_validation(client):
    assert [w["symbol"] for w in client.get("/api/watchlist").json()] == ["AAPL"]
    assert client.post("/api/watchlist", json={"symbol": " msft "}).status_code == 201
    assert client.post("/api/watchlist", json={"symbol": "NOPE"}).status_code == 404
    assert client.post("/api/watchlist", json={"symbol": "bad sym!"}).status_code == 422
    assert client.delete("/api/watchlist/MSFT").status_code == 204
    assert [w["symbol"] for w in client.get("/api/watchlist").json()] == ["AAPL"]


def test_watchlist_sentiment_toggle(client):
    plain = client.get("/api/watchlist").json()[0]
    assert plain["sentiment"] is None
    scored = client.get("/api/watchlist?sentiment=true").json()[0]
    assert scored["sentiment"]["label"] == "Bullish"  # +3 surge/record/profit vs -1 lawsuit


def test_candles_include_indicators(client):
    body = client.get("/api/market/candles/AAPL?days=25").json()
    assert len(body["candles"]) == 25
    assert len(body["sma20"]) == 6
    assert body["stats"]["high"] == 36


def test_alert_lifecycle(client):
    # price is 100: a "below 105" alert would fire instantly -> rejected
    assert client.post("/api/alerts", json={"symbol": "AAPL", "condition": "below", "target_price": 105}).status_code == 422
    assert client.post("/api/alerts", json={"symbol": "AAPL", "condition": "sideways", "target_price": 1}).status_code == 422
    assert client.post("/api/alerts", json={"symbol": "AAPL", "condition": "below", "target_price": -1}).status_code == 422

    created = client.post("/api/alerts", json={"symbol": "AAPL", "condition": "below", "target_price": 90})
    assert created.status_code == 201
    alert_id = created.json()["id"]

    FakeProvider.prices["AAPL"] = 89.0
    fake_market.cache = type(fake_market.cache)()  # drop cached quote
    alerts = {a["id"]: a for a in client.get("/api/alerts").json()}
    assert alerts[alert_id]["is_active"] is False
    assert alerts[alert_id]["triggered_price"] == 89.0

    # notification is delivered exactly once
    first = client.post("/api/alerts/notifications/pull").json()
    assert [n["alert_id"] for n in first] == [alert_id]
    assert first[0]["message"] == "AAPL dropped below $90.00 (triggered at $89.00)"
    assert client.post("/api/alerts/notifications/pull").json() == []
    FakeProvider.prices["AAPL"] = 100.0
    fake_market.cache = type(fake_market.cache)()

    assert client.delete(f"/api/alerts/{alert_id}").status_code == 204


def test_portfolio_pnl(client):
    client.post("/api/portfolio/positions", json={"symbol": "AAPL", "quantity": 10, "entry_price": 80})
    client.post("/api/portfolio/positions", json={"symbol": "MSFT", "quantity": 1, "entry_price": 500})
    assert client.post("/api/portfolio/positions", json={"symbol": "AAPL", "quantity": 0, "entry_price": 1}).status_code == 422
    body = client.get("/api/portfolio").json()
    assert body["total_cost"] == 1300.0
    assert body["total_value"] == 1400.0
    assert body["total_pnl"] == 100.0
    assert body["total_pnl_percent"] == pytest.approx(7.69)

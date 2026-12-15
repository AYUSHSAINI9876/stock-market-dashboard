"""Market Data Engine.

A provider chain (Finnhub -> Alpha Vantage -> Mock) behind one service:
  * each provider adapts its vendor's JSON into one internal shape;
  * the service tries providers in order, falling back on outages / rate limits,
    but NOT on "symbol not found" (that answer is authoritative);
  * a TTL cache keeps us inside free-tier rate limits (Alpha Vantage: 25 req/day);
  * derived numbers (change, % change) are computed here, never trusted from the vendor.
"""
from __future__ import annotations

import hashlib
import logging
import random
import threading
import time
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from ..config import settings

log = logging.getLogger(__name__)


class ProviderError(Exception):
    """Provider unavailable, rate limited or returned junk: try the next provider."""


class SymbolNotFoundError(Exception):
    """A real provider says this ticker does not exist: do not fall back."""


# --------------------------------------------------------------------------- providers


class MarketDataProvider(ABC):
    name = "base"

    @abstractmethod
    def quote(self, symbol: str) -> dict:
        """Return {price, prev_close, open, high, low, volume, timestamp}."""

    @abstractmethod
    def daily_candles(self, symbol: str, days: int) -> list[dict]:
        """Return [{time: 'YYYY-MM-DD', open, high, low, close, volume}] oldest first."""

    @abstractmethod
    def news_headlines(self, symbol: str, limit: int) -> list[str]:
        """Return the latest news headlines for the ticker."""


class _HttpProvider(MarketDataProvider):
    base_url = ""

    def __init__(self, api_key: str, timeout: float = 8.0):
        self.api_key = api_key
        self.client = httpx.Client(timeout=timeout)

    def _get(self, path: str, params: dict) -> Any:
        try:
            resp = self.client.get(self.base_url + path, params=params)
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name}: network error ({exc.__class__.__name__})") from exc
        if resp.status_code == 429:
            raise ProviderError(f"{self.name}: rate limited")
        if resp.status_code >= 400:
            raise ProviderError(f"{self.name}: HTTP {resp.status_code}")
        try:
            return resp.json()
        except ValueError as exc:
            raise ProviderError(f"{self.name}: invalid JSON") from exc


class FinnhubProvider(_HttpProvider):
    name = "finnhub"
    base_url = "https://finnhub.io/api/v1"

    def _get(self, path: str, params: dict) -> Any:
        return super()._get(path, {**params, "token": self.api_key})

    def quote(self, symbol: str) -> dict:
        d = self._get("/quote", {"symbol": symbol})
        if not isinstance(d, dict) or "c" not in d:
            raise ProviderError("finnhub: unexpected quote payload")
        if not d.get("c") and not d.get("pc"):
            raise SymbolNotFoundError(symbol)
        return {
            "price": float(d["c"]),
            "prev_close": float(d["pc"]),
            "open": float(d.get("o") or 0),
            "high": float(d.get("h") or 0),
            "low": float(d.get("l") or 0),
            "volume": None,
            "timestamp": int(d.get("t") or time.time()),
        }

    def daily_candles(self, symbol: str, days: int) -> list[dict]:
        # NOTE: /stock/candle is premium-only on Finnhub's current plans; on a
        # free key this raises ProviderError and the chain falls through.
        now = int(time.time())
        start = now - int(days * 1.6 * 86400) - 10 * 86400
        d = self._get("/stock/candle", {"symbol": symbol, "resolution": "D", "from": start, "to": now})
        if not isinstance(d, dict) or d.get("s") != "ok":
            reason = d.get("error") or d.get("s") if isinstance(d, dict) else "bad payload"
            raise ProviderError(f"finnhub: candles unavailable ({reason})")
        rows = [
            {
                "time": datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d"),
                "open": o, "high": h, "low": low, "close": c, "volume": int(v),
            }
            for t, o, h, low, c, v in zip(d["t"], d["o"], d["h"], d["l"], d["c"], d["v"])
        ]
        return rows[-days:]

    def news_headlines(self, symbol: str, limit: int) -> list[str]:
        today = date.today()
        d = self._get("/company-news", {
            "symbol": symbol, "from": (today - timedelta(days=7)).isoformat(), "to": today.isoformat(),
        })
        if not isinstance(d, list):
            raise ProviderError("finnhub: bad news payload")
        heads = [item["headline"].strip() for item in d if item.get("headline")]
        if not heads:
            raise ProviderError("finnhub: no recent news")
        return heads[:limit]


class AlphaVantageProvider(_HttpProvider):
    name = "alphavantage"
    base_url = "https://www.alphavantage.co"

    def _query(self, **params: str) -> dict:
        d = self._get("/query", {**params, "apikey": self.api_key})
        if not isinstance(d, dict):
            raise ProviderError("alphavantage: bad payload")
        if "Note" in d or "Information" in d:  # how AV signals rate limiting / premium endpoints
            raise ProviderError("alphavantage: rate limited or premium endpoint")
        if "Error Message" in d:
            raise SymbolNotFoundError(params.get("symbol") or params.get("tickers") or "")
        return d

    def quote(self, symbol: str) -> dict:
        q = self._query(function="GLOBAL_QUOTE", symbol=symbol).get("Global Quote") or {}
        if not q.get("05. price"):
            raise SymbolNotFoundError(symbol)
        return {
            "price": float(q["05. price"]),
            "prev_close": float(q["08. previous close"]),
            "open": float(q["02. open"]),
            "high": float(q["03. high"]),
            "low": float(q["04. low"]),
            "volume": int(float(q.get("06. volume") or 0)),
            "timestamp": int(time.time()),
        }

    def daily_candles(self, symbol: str, days: int) -> list[dict]:
        # Default outputsize is "compact" = last 100 sessions ("full" is premium on AV now).
        series = self._query(function="TIME_SERIES_DAILY", symbol=symbol).get("Time Series (Daily)")
        if not series:
            raise ProviderError("alphavantage: no daily series")
        rows = [
            {
                "time": day,
                "open": float(v["1. open"]), "high": float(v["2. high"]),
                "low": float(v["3. low"]), "close": float(v["4. close"]),
                "volume": int(float(v["5. volume"])),
            }
            for day, v in series.items()
        ]
        rows.sort(key=lambda r: r["time"])
        return rows[-days:]

    def news_headlines(self, symbol: str, limit: int) -> list[str]:
        # We deliberately ignore AV's own sentiment fields: scoring is our server-side Vibe Check.
        feed = self._query(function="NEWS_SENTIMENT", tickers=symbol).get("feed") or []
        heads = [item["title"].strip() for item in feed if item.get("title")]
        if not heads:
            raise ProviderError("alphavantage: no news")
        return heads[:limit]


class MockProvider(MarketDataProvider):
    """Deterministic synthetic market so the dashboard runs with no API key.

    History is a seeded random walk per symbol (same symbol -> same chart);
    the live quote jitters around the last close every 5 seconds.
    """

    name = "mock"
    _HISTORY_LEN = 520  # ~2 years of trading days

    _BULL = [
        "{s} shares surge after earnings beat expectations",
        "Analysts upgrade {s} citing strong growth outlook",
        "{s} hits record high as demand rallies",
        "{s} announces buyback as profit jumps",
        "{s} expands into new markets with upbeat guidance",
    ]
    _BEAR = [
        "{s} stock falls after revenue miss",
        "Regulators open probe into {s}; shares drop",
        "{s} downgraded on weak guidance and slowing sales",
        "{s} faces lawsuit over product recall",
        "{s} plunges as layoffs signal decline",
    ]
    _NEUTRAL = [
        "{s} to present at annual technology conference",
        "What to watch in {s} ahead of next week's report",
    ]

    @staticmethod
    def _rng(*parts: object) -> random.Random:
        seed = int(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)
        return random.Random(seed)

    def _history(self, symbol: str) -> list[dict]:
        rng = self._rng(symbol, "history")
        price = 40 + rng.random() * 360
        drift = rng.uniform(-0.0004, 0.0012)
        vol = rng.uniform(0.012, 0.028)

        days: list[date] = []
        d = date.today()
        while len(days) < self._HISTORY_LEN:
            if d.weekday() < 5:
                days.append(d)
            d -= timedelta(days=1)
        days.reverse()

        rows = []
        for day in days:
            open_ = price
            close = max(1.0, open_ * (1 + rng.gauss(drift, vol)))
            high = max(open_, close) * (1 + abs(rng.gauss(0, vol / 2)))
            low = min(open_, close) * (1 - abs(rng.gauss(0, vol / 2)))
            rows.append({
                "time": day.isoformat(),
                "open": round(open_, 2), "high": round(high, 2),
                "low": round(low, 2), "close": round(close, 2),
                "volume": int(rng.uniform(5e6, 6e7)),
            })
            price = close * (1 + rng.gauss(0, vol / 4))  # overnight gap
        return rows

    def quote(self, symbol: str) -> dict:
        hist = self._history(symbol)
        last, prev = hist[-1], hist[-2]
        jitter = self._rng(symbol, int(time.time() // 5)).gauss(0, 0.002)
        price = round(last["close"] * (1 + jitter), 2)
        return {
            "price": price,
            "prev_close": prev["close"],
            "open": last["open"],
            "high": max(last["high"], price),
            "low": min(last["low"], price),
            "volume": last["volume"],
            "timestamp": int(time.time()),
        }

    def daily_candles(self, symbol: str, days: int) -> list[dict]:
        return self._history(symbol)[-days:]

    def news_headlines(self, symbol: str, limit: int) -> list[str]:
        rng = self._rng(symbol, "news", date.today().isoformat(), int(time.time() // 3600))
        bias = rng.random()  # how bullish this symbol's news cycle is right now
        heads = []
        for _ in range(limit):
            r = rng.random()
            pool = self._NEUTRAL if r < 0.2 else (self._BULL if r < 0.2 + 0.8 * bias else self._BEAR)
            heads.append(rng.choice(pool).format(s=symbol))
        return heads


# --------------------------------------------------------------------------- service


class TTLCache:
    def __init__(self) -> None:
        self._data: dict[tuple, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: tuple) -> Any | None:
        with self._lock:
            item = self._data.get(key)
            if item and item[0] > time.monotonic():
                return item[1]
            return None

    def set(self, key: tuple, value: Any, ttl: int) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + ttl, value)


class MarketDataService:
    # After a provider fails an (operation, symbol) it is skipped for this long, so a
    # rate-limited or premium-only endpoint isn't hammered on every poll.
    PROVIDER_COOLDOWN_S = 60

    def __init__(self, providers: list[MarketDataProvider]):
        if not providers:
            raise ValueError("at least one market data provider is required")
        self.providers = providers
        self.cache = TTLCache()
        self._cooldown_until: dict[tuple[str, str, str], float] = {}

    @property
    def provider_names(self) -> list[str]:
        return [p.name for p in self.providers]

    def _call(self, op: str, symbol: str, *args: Any) -> tuple[str, Any]:
        errors = []
        for provider in self.providers:
            key = (provider.name, op, symbol)
            if self._cooldown_until.get(key, 0.0) > time.monotonic():
                errors.append(f"{provider.name}: cooling down after a recent failure")
                continue
            try:
                return provider.name, getattr(provider, op)(symbol, *args)
            except SymbolNotFoundError:
                raise
            except ProviderError as exc:
                errors.append(str(exc))
            except (KeyError, ValueError, TypeError) as exc:  # vendor changed its JSON shape
                errors.append(f"{provider.name}: unparseable response ({exc!r})")
            self._cooldown_until[key] = time.monotonic() + self.PROVIDER_COOLDOWN_S
            log.warning("%s(%s) failed on %s, falling back: %s", op, symbol, provider.name, errors[-1])
        raise ProviderError("; ".join(errors))

    def get_quote(self, symbol: str) -> dict:
        key = ("quote", symbol)
        if (cached := self.cache.get(key)) is not None:
            return cached
        source, raw = self._call("quote", symbol)
        price, prev = float(raw["price"]), float(raw["prev_close"])
        change = price - prev
        quote = {
            "symbol": symbol,
            "price": round(price, 4),
            "prev_close": round(prev, 4),
            "change": round(change, 4),
            "change_percent": round(change / prev * 100, 4) if prev else 0.0,
            "open": raw.get("open"),
            "high": raw.get("high"),
            "low": raw.get("low"),
            "volume": raw.get("volume"),
            "timestamp": raw["timestamp"],
            "source": source,
        }
        self.cache.set(key, quote, settings.quote_cache_ttl)
        return quote

    def get_candles(self, symbol: str, days: int) -> dict:
        key = ("candles", symbol, days)
        if (cached := self.cache.get(key)) is not None:
            return cached
        source, rows = self._call("daily_candles", symbol, days)
        result = {"symbol": symbol, "source": source, "candles": rows}
        self.cache.set(key, result, settings.history_cache_ttl)
        return result

    def get_headlines(self, symbol: str, limit: int = 10) -> dict:
        key = ("news", symbol, limit)
        if (cached := self.cache.get(key)) is not None:
            return cached
        source, heads = self._call("news_headlines", symbol, limit)
        result = {"symbol": symbol, "source": source, "headlines": heads}
        self.cache.set(key, result, settings.news_cache_ttl)
        return result


def build_market_service() -> MarketDataService:
    providers: list[MarketDataProvider] = []
    if settings.finnhub_api_key:
        providers.append(FinnhubProvider(settings.finnhub_api_key))
    if settings.alpha_vantage_api_key:
        providers.append(AlphaVantageProvider(settings.alpha_vantage_api_key))
    if settings.allow_mock_fallback or not providers:
        providers.append(MockProvider())
    return MarketDataService(providers)


market_service = build_market_service()


def get_market() -> MarketDataService:
    """FastAPI dependency (overridable in tests)."""
    return market_service

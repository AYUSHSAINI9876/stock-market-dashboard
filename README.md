# Stock Market Dashboard

[![CI](https://github.com/AYUSHSAINI9876/stock-market-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/AYUSHSAINI9876/stock-market-dashboard/actions/workflows/ci.yml)

A financial monitoring tool with near-real-time quotes, interactive candlestick charts, a persistent
watchlist, price-target alerts, a portfolio P&L tracker and a headline **sentiment "vibe check"**.

**Stack:** FastAPI · SQLAlchemy 2 · PostgreSQL 16 · Finnhub / Alpha Vantage · vanilla ES-module
frontend · TradingView lightweight-charts.

![Dashboard with the Sentiment Analysis toggle on](docs/screenshot.png)
*Sentiment Analysis on: card borders turn green (Bullish) or red (Bearish), and the selected ticker's
scored headlines are listed under the chart. Shareable view: `/?sentiment=on`.*

---

## Requirement → implementation map

| Problem-statement requirement | Where it lives |
|---|---|
| **Candlestick charts** – interactive, zoom & pan | `frontend/js/chart.js` (mouse-wheel/pinch zoom, drag pan, *Reset zoom*, 1M–2Y ranges, volume pane, SMA 20/50 overlays computed server-side in `services/indicators.py`) |
| **Watchlist sidebar** – persistent, current price + daily % change | `tickers` table (`in_watchlist`), `services/watchlist.py`, `GET/POST/DELETE /api/watchlist`; % change computed in `MarketDataService.get_quote` |
| **Alert system** – "Price Target" form (e.g. drops below $X) | Form in the *Price Alerts* panel → `POST /api/alerts` (`above`/`below`); `services/alerts.py` validates, a background worker evaluates every 20 s, `POST /api/alerts/notifications/pull` delivers each fired alert once (toast + browser notification); active alerts drawn as dashed lines on the chart |
| **Market Data Engine** – Alpha Vantage or Finnhub, real-time + historical | `services/market_data.py`: `FinnhubProvider` (quote, candles, company news), `AlphaVantageProvider` (`GLOBAL_QUOTE`, `TIME_SERIES_DAILY`, `NEWS_SENTIMENT`), `MockProvider` fallback; provider chain with TTL caching |
| **Portfolio Manager** – PostgreSQL schema: tickers, entry prices, alert thresholds | `backend/schema.sql` (DDL), `app/models.py` (ORM), `services/portfolio.py` (Decimal P&L) |
| **Vibe Check** – sentiment toggle → backend scores latest headlines → Bullish/Bearish changes card border | Header toggle → `GET /api/watchlist?sentiment=true` → `services/sentiment.py` scores headlines → card border turns green (Bullish) / red (Bearish); per-headline breakdown under the chart; also `GET /api/sentiment/{symbol}` |
| **All business logic server-side** | % change, P&L, SMA/period stats, symbol & price validation, alert rules/evaluation/notification delivery and sentiment all run in `backend/app/services`. The frontend only renders JSON and formats numbers. |

---

## Architecture

```
backend/
  schema.sql              PostgreSQL DDL (applied by docker-compose on first boot)
  app/
    main.py               app factory: routers, error handlers, alert worker, static frontend
    config.py             env/.env settings
    database.py           engine + session dependency
    models.py             Ticker, Position, Alert
    schemas.py            Pydantic request/response contracts (all input validation)
    errors.py             domain errors → HTTP status codes
    routers/              thin HTTP layer: market, watchlist, portfolio, alerts
    services/             business logic
      market_data.py      provider chain + TTL cache (the Market Data Engine)
      indicators.py       SMA, period high/low/return
      sentiment.py        lexicon headline sentiment (the Vibe Check)
      watchlist.py        ticker registry + watchlist
      portfolio.py        positions + P&L
      alerts.py           alert rules, evaluation, notifications
  tests/test_api.py       unit + API tests (fake provider, isolated DB)
frontend/
  index.html, css/styles.css
  js/api.js               HTTP client
  js/chart.js             candlestick chart wrapper
  js/watchlist.js, alerts.js, portfolio.js   render-only components
  js/main.js              controller: state, events, polling
```

**Request flow:** browser → router (validates via Pydantic) → service (business rules) →
`MarketDataService` (cache → Finnhub → Alpha Vantage → Mock) and/or SQLAlchemy → JSON.

### Database schema (PostgreSQL)

```
tickers(symbol PK, name, in_watchlist, created_at)
positions(id PK, symbol FK→tickers, quantity NUMERIC>0, entry_price NUMERIC>0, opened_at)
alerts(id PK, symbol FK→tickers, condition IN('above','below'), target_price NUMERIC>0,
       is_active, triggered_at, triggered_price, notified, created_at)
```
`NUMERIC(18,4)` for money (no float rounding), `CHECK` constraints mirror the API validation, and
a partial index `ON alerts(symbol) WHERE is_active` serves the alert worker's scan. Removing a
ticker from the watchlist keeps it in `tickers` if positions/alerts still reference it.

---

## Running it

```bash
# 1. PostgreSQL
docker compose up -d db                      # Postgres 16 on :5432, schema.sql applied

# 2. API + UI
cp .env.example .env                         # add FINNHUB_API_KEY and/or ALPHA_VANTAGE_API_KEY
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000    # open http://localhost:8000
```

Or the whole stack in containers: `docker compose up --build` → http://localhost:8000.

* **Recommended live setup:** a free Finnhub key (real-time quotes + company news, 60 req/min)
  plus a free Alpha Vantage key (daily candles). Put both in `.env`.
* **Check the real-API path without signing up:** set `ALPHA_VANTAGE_API_KEY=demo`. Alpha Vantage's
  public demo key serves IBM's quote and daily candles and AAPL's news headlines (tested live);
  other symbols fall back to mock. Each card and the chart show which provider served the data.
* **No API key?** It still runs: the chain falls back to a deterministic mock market (seeded
  random walk + synthetic headlines), and the header badge shows which provider served the data.
* **No Postgres?** Leave `DATABASE_URL` unset and the API uses a local SQLite file (dev only).
* Free-tier notes: Finnhub's `/stock/candle` is premium-only and Alpha Vantage allows 25
  requests/day, which is why the chain falls back per call (e.g. Finnhub quotes + Alpha Vantage
  candles) and why quotes/candles/news are cached for 15 s / 1 h / 10 min.
* Interactive API docs: http://localhost:8000/docs

### Tests

```bash
cd backend
python -m pytest -q                                                   # SQLite
TEST_DATABASE_URL=postgresql+psycopg2://stocks:stocks@localhost:5432/stocks_test python -m pytest -q
```

---

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | status + active provider chain |
| GET | `/api/market/quote/{symbol}` | live quote with server-computed change / % change |
| GET | `/api/market/candles/{symbol}?days=130` | daily OHLCV + SMA20/SMA50 + period stats |
| GET | `/api/sentiment/{symbol}` | headline sentiment for one ticker |
| GET | `/api/watchlist?sentiment=true` | watchlist with quotes (+ sentiment when toggled on) |
| POST / DELETE | `/api/watchlist`, `/api/watchlist/{symbol}` | add (symbol verified upstream) / remove |
| GET | `/api/portfolio` | positions with cost basis, market value, P&L, totals |
| POST / DELETE | `/api/portfolio/positions`, `/api/portfolio/positions/{id}` | open / close a position |
| GET / POST / DELETE | `/api/alerts`, `/api/alerts/{id}` | list (with distance to target) / create / delete |
| POST | `/api/alerts/notifications/pull` | fired alerts not yet shown; marks them delivered |

Errors are JSON `{"detail": ...}`: 404 for an unknown ticker or id, 422 for validation or business-rule
violations (e.g. a "below" alert whose target is already above the current price), 503 when every data
provider fails.

---

## Design notes

* **Provider chain:** each adapter converts its vendor's JSON into one internal shape. Outages, rate
  limits and premium-only endpoints raise `ProviderError`, so the next provider is tried. *Unknown
  symbol* raises `SymbolNotFoundError`, which is authoritative and never falls back, so a typo can't be
  "fixed" by mock data. A failed (provider, operation, symbol) cools down for 60 s, so a rate-limited
  or premium-only endpoint isn't retried on every poll.
* **Real-time:** the UI polls every 10 s. The server-side quote cache (15 s TTL) means many tabs
  cost one upstream call, which keeps free tiers alive. A WebSocket/SSE push would be the next step.
* **Alerts:** an asyncio worker (`ALERT_CHECK_INTERVAL`) evaluates active alerts even with no browser
  open. A fired alert is deactivated (fires once) and records the price and time. The `notified` flag
  makes UI delivery at-most-once.
* **Sentiment (dummy, as the brief asks):** +1 per bullish word, −1 per bearish word, and a negator
  ("not", "no", …) flips the next word. The ticker score is net/gross in [−1, 1]: ≥ 0 → **Bullish**,
  < 0 → **Bearish**. It's deterministic and explainable, and could be replaced by a real model behind
  the same `analyze_headlines()` signature.
* **Money math** uses `Decimal` end-to-end (DB `NUMERIC`, Pydantic `Decimal` inputs) and is rounded to
  cents only at the response edge.

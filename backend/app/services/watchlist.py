"""Watchlist + ticker registry logic."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import NotFoundError, UpstreamError
from ..models import Ticker
from .market_data import MarketDataService, ProviderError, SymbolNotFoundError
from .sentiment import analyze_symbol


def ensure_ticker(db: Session, symbol: str, watch: bool = False) -> Ticker:
    """Get-or-create a ticker row. Positions/alerts register tickers without watching them."""
    ticker = db.get(Ticker, symbol)
    if ticker is None:
        ticker = Ticker(symbol=symbol, in_watchlist=watch)
        db.add(ticker)
    elif watch:
        ticker.in_watchlist = True
    return ticker


def verify_symbol(market: MarketDataService, symbol: str) -> dict:
    """Confirm the symbol exists upstream before we persist it. Returns its quote."""
    try:
        return market.get_quote(symbol)
    except SymbolNotFoundError as exc:
        raise NotFoundError(f"Unknown ticker symbol '{symbol}'") from exc
    except ProviderError as exc:
        raise UpstreamError(f"Market data unavailable: {exc}") from exc


def watched_symbols(db: Session) -> list[str]:
    rows = db.scalars(select(Ticker.symbol).where(Ticker.in_watchlist).order_by(Ticker.created_at, Ticker.symbol))
    return list(rows)


def add_to_watchlist(db: Session, market: MarketDataService, symbol: str) -> dict:
    quote = verify_symbol(market, symbol)
    ensure_ticker(db, symbol, watch=True)
    db.commit()
    return {"symbol": symbol, "quote": quote}


def remove_from_watchlist(db: Session, symbol: str) -> None:
    ticker = db.get(Ticker, symbol)
    if ticker is None or not ticker.in_watchlist:
        raise NotFoundError(f"{symbol} is not in the watchlist")
    if ticker.positions or ticker.alerts:
        ticker.in_watchlist = False  # keep history for positions/alerts
    else:
        db.delete(ticker)
    db.commit()


def build_watchlist(db: Session, market: MarketDataService, include_sentiment: bool) -> list[dict]:
    items = []
    for symbol in watched_symbols(db):
        item: dict = {"symbol": symbol}
        try:
            item["quote"] = market.get_quote(symbol)
            if include_sentiment:
                item["sentiment"] = analyze_symbol(market, symbol)
        except (ProviderError, SymbolNotFoundError) as exc:
            item["error"] = str(exc) or "unavailable"
        items.append(item)
    return items


def seed_defaults(db: Session, symbols: list[str]) -> None:
    """First boot only: give the dashboard something to show."""
    if db.scalar(select(Ticker.symbol).limit(1)) is not None:
        return
    for symbol in symbols:
        db.add(Ticker(symbol=symbol, in_watchlist=True))
    db.commit()

from fastapi import APIRouter, Depends, Query

from ..errors import NotFoundError, UpstreamError
from ..schemas import CandleResponse, Quote, Sentiment, normalize_symbol
from ..services import indicators
from ..services.market_data import MarketDataService, ProviderError, SymbolNotFoundError, get_market
from ..services.sentiment import analyze_symbol

router = APIRouter(prefix="/api", tags=["market"])


def _symbol(symbol: str) -> str:
    try:
        return normalize_symbol(symbol)
    except ValueError as exc:
        raise NotFoundError(str(exc)) from exc


def _upstream(fn, *args):
    try:
        return fn(*args)
    except SymbolNotFoundError as exc:
        raise NotFoundError(f"Unknown ticker symbol '{exc}'") from exc
    except ProviderError as exc:
        raise UpstreamError(f"Market data unavailable: {exc}") from exc


@router.get("/market/quote/{symbol}", response_model=Quote)
def get_quote(symbol: str, market: MarketDataService = Depends(get_market)):
    return _upstream(market.get_quote, _symbol(symbol))


@router.get("/market/candles/{symbol}", response_model=CandleResponse)
def get_candles(
    symbol: str,
    days: int = Query(180, ge=10, le=520, description="Number of daily sessions"),
    market: MarketDataService = Depends(get_market),
):
    data = _upstream(market.get_candles, _symbol(symbol), days)
    candles = data["candles"]
    return {
        **data,
        "sma20": indicators.sma(candles, 20),
        "sma50": indicators.sma(candles, 50),
        "stats": indicators.period_stats(candles),
    }


@router.get("/sentiment/{symbol}", response_model=Sentiment)
def get_sentiment(symbol: str, market: MarketDataService = Depends(get_market)):
    return _upstream(analyze_symbol, market, _symbol(symbol))

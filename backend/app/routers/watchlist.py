from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import WatchlistAdd, WatchlistItem, normalize_symbol
from ..services import watchlist as service
from ..services.market_data import MarketDataService, get_market

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


@router.get("", response_model=list[WatchlistItem])
def list_watchlist(
    sentiment: bool = Query(False, description="Run headline sentiment analysis per ticker"),
    db: Session = Depends(get_db),
    market: MarketDataService = Depends(get_market),
):
    return service.build_watchlist(db, market, include_sentiment=sentiment)


@router.post("", response_model=WatchlistItem, status_code=201)
def add_symbol(payload: WatchlistAdd, db: Session = Depends(get_db), market: MarketDataService = Depends(get_market)):
    return service.add_to_watchlist(db, market, payload.symbol)


@router.delete("/{symbol}", status_code=204)
def remove_symbol(symbol: str, db: Session = Depends(get_db)):
    service.remove_from_watchlist(db, normalize_symbol(symbol))
    return Response(status_code=204)

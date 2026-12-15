from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import PortfolioSummary, PositionCreate
from ..services import portfolio as service
from ..services.market_data import MarketDataService, get_market

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("", response_model=PortfolioSummary)
def get_portfolio(db: Session = Depends(get_db), market: MarketDataService = Depends(get_market)):
    return service.portfolio_summary(db, market)


@router.post("/positions", status_code=201)
def add_position(payload: PositionCreate, db: Session = Depends(get_db), market: MarketDataService = Depends(get_market)):
    position = service.add_position(db, market, payload.symbol, payload.quantity, payload.entry_price)
    return {"id": position.id, "symbol": position.symbol}


@router.delete("/positions/{position_id}", status_code=204)
def delete_position(position_id: int, db: Session = Depends(get_db)):
    service.delete_position(db, position_id)
    return Response(status_code=204)

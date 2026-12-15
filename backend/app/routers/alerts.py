from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import AlertCreate, AlertNotification, AlertOut
from ..services import alerts as service
from ..services.market_data import MarketDataService, get_market

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertOut])
def list_alerts(db: Session = Depends(get_db), market: MarketDataService = Depends(get_market)):
    return service.list_alerts(db, market)


@router.post("", response_model=AlertOut, status_code=201)
def create_alert(payload: AlertCreate, db: Session = Depends(get_db), market: MarketDataService = Depends(get_market)):
    return service.create_alert(db, market, payload.symbol, payload.condition, payload.target_price)


@router.post("/notifications/pull", response_model=list[AlertNotification])
def pull_notifications(db: Session = Depends(get_db), market: MarketDataService = Depends(get_market)):
    """Return fired-but-undelivered alerts and mark them delivered (at-most-once)."""
    return service.pull_notifications(db, market)


@router.delete("/{alert_id}", status_code=204)
def delete_alert(alert_id: int, db: Session = Depends(get_db)):
    service.delete_alert(db, alert_id)
    return Response(status_code=204)

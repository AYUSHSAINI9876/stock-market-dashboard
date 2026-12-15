"""FastAPI entrypoint: wires routers, error handling, the alert worker and the static frontend."""
import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import Base, SessionLocal, engine
from .errors import DomainError
from .routers import alerts, market, portfolio, watchlist
from .services import alerts as alert_service
from .services import watchlist as watchlist_service
from .services.market_data import market_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("stock-dashboard")


def _check_alerts_once() -> None:
    with SessionLocal() as db:
        alert_service.evaluate_alerts(db, market_service)


async def _alert_worker(stop: asyncio.Event) -> None:
    """Periodically evaluates active alerts so they fire even with no browser open."""
    while not stop.is_set():
        try:
            await asyncio.to_thread(_check_alerts_once)
        except Exception:  # never let one bad tick kill the worker
            log.exception("alert check failed")
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=settings.alert_check_interval)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        watchlist_service.seed_defaults(db, settings.default_watchlist)
    log.info("market data providers: %s", " -> ".join(market_service.provider_names))

    stop = asyncio.Event()
    worker = asyncio.create_task(_alert_worker(stop)) if settings.alert_check_interval > 0 else None
    yield
    stop.set()
    if worker:
        await worker


app = FastAPI(title="Stock Market Dashboard API", version="1.0.0", lifespan=lifespan)


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "providers": market_service.provider_names}


for module in (market, watchlist, portfolio, alerts):
    app.include_router(module.router)

if settings.frontend_dir.exists():
    app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")

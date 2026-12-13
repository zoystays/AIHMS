"""FastAPI application entry point for AIHMS Rates & Inventory backend."""
import os
import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import SessionLocal, check_db_connection
from app.routers.auth import router as auth_router
from app.routers.bookings import expire_tentative_bookings, router as bookings_router
from app.routers.bulk import router as bulk_router
from app.routers.hotels import router as hotels_router
from app.routers.hotel_admin import router as hotel_admin_router
from app.routers.logs import router as logs_router
from app.routers.rates import router as rates_router
from app.routers.rooms import router as rooms_router
from app.routers.settings import router as settings_router
from app.routers.super_admin import router as super_admin_router
from app.routers.webhooks import router as webhooks_router
from app.seed import init_and_seed


async def _tentative_expiration_loop() -> None:
    """Periodically release inventory for expired tentative block reservations."""
    while True:
        try:
            with SessionLocal() as db:
                expire_tentative_bookings(db)
        except Exception:
            pass
        await asyncio.sleep(15)



@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Start the application without modifying the production database schema."""
    if os.getenv("APP_ENV", "development").lower() != "production":
        init_and_seed()

    with SessionLocal() as db:
        expire_tentative_bookings(db)

    worker = asyncio.create_task(_tentative_expiration_loop())
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker

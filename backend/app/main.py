
"""FastAPI application entry point for AIHMS Rates & Inventory backend."""

import os
import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import SessionLocal, check_db_connection
from app.routers.auth import router as auth_router
from app.routers.booking_engine import router as booking_engine_router
from app.routers.bookings import expire_tentative_bookings, router as bookings_router
from app.routers.bulk import router as bulk_router
from app.routers.hotels import router as hotels_router
from app.routers.hotel_admin import router as hotel_admin_router
from app.routers.hotel_staff_auth import router as hotel_staff_auth_router
from app.routers.hotel_staff_management import router as hotel_staff_management_router
from app.routers.hotel_staff_portal import router as hotel_staff_portal_router
from app.routers.logs import router as logs_router
from app.routers.platform_auth import router as platform_auth_router
from app.routers.platform_portal import router as platform_portal_router
from app.routers.platform_sub_users import router as platform_sub_users_router
from app.routers.public_onboarding import router as public_onboarding_router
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
    """Start the application safely without automatic schema/seed writes unless opted in."""
    if os.getenv("AUTO_INIT_DB", "false").strip().lower() == "true":
        init_and_seed()

    with SessionLocal() as db:
        try:
            expire_tentative_bookings(db)
        except SQLAlchemyError as exc:
            logging.getLogger(__name__).warning(
                "Initial tentative booking cleanup skipped (database unavailable); "
                "background loop will retry: %s",
                exc,
            )

    worker = asyncio.create_task(_tentative_expiration_loop())
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker


app = FastAPI(
    title="AIHMS Rates & Inventory API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(rates_router)
app.include_router(rooms_router)
app.include_router(bulk_router)
app.include_router(bookings_router)
app.include_router(settings_router)
app.include_router(logs_router)
app.include_router(webhooks_router)
app.include_router(hotels_router)
app.include_router(hotel_admin_router)
app.include_router(super_admin_router)
app.include_router(public_onboarding_router)
app.include_router(platform_auth_router)
app.include_router(platform_sub_users_router)
app.include_router(platform_portal_router)
app.include_router(hotel_staff_auth_router)
app.include_router(hotel_staff_management_router)
app.include_router(hotel_staff_portal_router)
app.include_router(booking_engine_router)


@app.get("/", tags=["Health"])
def root():
    """Provide basic API service metadata at the root URL."""
    return {
        "status": "ok",
        "service": "AIHMS Rates & Inventory API",
        "health": "/api/health",
        "docs": "/docs",
    }


@app.get("/api/health", tags=["Health"])
def health_check():
    """Confirm API availability and live MySQL connection."""
    try:
        check_db_connection()
        return {"status": "ok", "database": "connected"}
    except SQLAlchemyError as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "database": "disconnected", "detail": str(exc)},
        )

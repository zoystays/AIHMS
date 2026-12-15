"""SQLAlchemy database engine, session factory, and connection helpers."""

import os
from collections.abc import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from pathlib import Path

from app.config import settings


def build_database_url() -> URL:
    """Build a safe MySQL connection URL from environment settings."""
    return URL.create(
        drivername="mysql+pymysql",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"charset": "utf8mb4"},
    )


# CA_CERT_PATH = Path(__file__).resolve().parent.parent / "isrgrootx1.pem"

engine = create_engine(
    build_database_url(),
    pool_size=int(os.getenv("DB_POOL_SIZE", "10")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "10")),
    pool_pre_ping=True,
    pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "280")),
    future=True,
    # connect_args={
    #     "ssl": {
    #         "ca": str(CA_CERT_PATH)
    #     }
    # },
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> None:
    """Execute a lightweight query to verify MySQL connectivity."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

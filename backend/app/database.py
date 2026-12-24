"""SQLAlchemy database engine, session factory, and connection helpers."""

from dataclasses import dataclass
import os
from collections.abc import Generator
from threading import Lock
from weakref import WeakKeyDictionary

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Connection, Engine, URL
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

# engine = create_engine(
#     build_database_url(),
#     pool_size=int(os.getenv("DB_POOL_SIZE", "10")),
#     max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "10")),
#     pool_pre_ping=True,
#     pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "280")),
#     future=True,
#     # connect_args={
#     #     "ssl": {
#     #         "ca": str(CA_CERT_PATH)
#     #     }
#     # },
# )


engine = create_engine(
    build_database_url(),
    pool_size=3,
    max_overflow=2,
    pool_timeout=3,
    pool_recycle=1800,
    pool_pre_ping=True,
    connect_args={
        "connect_timeout": 3,
        "read_timeout": 3,
        "write_timeout": 3
    }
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


@dataclass(frozen=True)
class SchemaCapabilities:
    """Runtime schema capability flags for safe unmigrated-vs-migrated Option A operation."""

    has_option_a_user_cols: bool = False
    has_session_scope: bool = False
    has_session_property_id: bool = False
    has_hotel_ownerships: bool = False
    has_user_permission_overrides: bool = False
    has_property_approval_status: bool = False


_SCHEMA_CACHE: WeakKeyDictionary[Engine, SchemaCapabilities] = WeakKeyDictionary()
_SCHEMA_CACHE_LOCK = Lock()

_OPTION_A_USER_COLS = frozenset(
    {
        "legacy_role",
        "needs_property_assignment",
        "platform_role_id",
        "hotel_role_id",
        "created_by_user_id",
        "last_login_at",
        "legacy_source_table",
        "legacy_source_id",
    }
)


def get_schema_capabilities(db_or_bind: Session | Engine | Connection | object) -> SchemaCapabilities:
    """Inspect connected database schema once per Engine to support unmigrated DBs safely."""
    bind: Engine | None = None
    if isinstance(db_or_bind, Session):
        raw_bind = db_or_bind.get_bind()
        if isinstance(raw_bind, Connection):
            bind = raw_bind.engine
        elif isinstance(raw_bind, Engine):
            bind = raw_bind
    elif isinstance(db_or_bind, Connection):
        bind = db_or_bind.engine
    elif isinstance(db_or_bind, Engine):
        bind = db_or_bind

    if bind is None:
        return SchemaCapabilities()

    with _SCHEMA_CACHE_LOCK:
        cached = _SCHEMA_CACHE.get(bind)
        if cached is not None:
            return cached

    insp = inspect(db_or_bind.connection() if isinstance(db_or_bind, Session) else bind)
    tables = set(insp.get_table_names())
    user_cols = {c["name"] for c in insp.get_columns("users")} if "users" in tables else set()
    prop_cols = {c["name"] for c in insp.get_columns("properties")} if "properties" in tables else set()
    sess_cols = (
        {c["name"] for c in insp.get_columns("auth_sessions")}
        if "auth_sessions" in tables
        else set()
    )
    caps = SchemaCapabilities(
        has_option_a_user_cols=_OPTION_A_USER_COLS.issubset(user_cols),
        has_session_scope="session_scope" in sess_cols,
        has_session_property_id="property_id" in sess_cols,
        has_hotel_ownerships="hotel_ownerships" in tables,
        has_user_permission_overrides="user_permission_overrides" in tables,
        has_property_approval_status="approval_status" in prop_cols,
    )
    if "users" in tables:
        with _SCHEMA_CACHE_LOCK:
            _SCHEMA_CACHE[bind] = caps
    return caps

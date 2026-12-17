"""Idempotent database initializer and demo seeder."""

from datetime import date, timedelta
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.models import DailyInventory, Property, RatePlan, RoomType, User
from app.security import ROLE_DEFAULT_PERMISSIONS, hash_password

DEFAULT_BASE_DATE = date(2026, 12, 7)


def seed_database(db: Session) -> None:
    """Seed initial property, Deluxe Room, rate plans, and sample inventory if empty."""
    existing_prop = db.scalar(select(Property).limit(1))
    if existing_prop is not None:
        return

    prop = Property(
        name="AIHMS DEMO PROPERTY",
        city="NAGERCOIL",
        user_initial="H",
    )
    db.add(prop)
    db.flush()

    deluxe = RoomType(
        property_id=prop.id,
        code="deluxe",
        name="DELUXE ROOM",
        total_rooms=6,
        sort_order=1,
    )
    db.add(deluxe)
    db.flush()

    db.add_all(
        [
            RatePlan(
                room_type_id=deluxe.id,
                code="cp-s",
                label="DELUXE ROOM CP, S",
                base_rate=1500,
                is_bold=True,
                sort_order=1,
            ),
            RatePlan(
                room_type_id=deluxe.id,
                code="cp-d",
                label="DELUXE ROOM CP, D",
                base_rate=2500,
                is_bold=False,
                sort_order=2,
            ),
        ]
    )

    inventory_rows: list[DailyInventory] = []
    for offset in range(-14, 46):
        stay_date = DEFAULT_BASE_DATE + timedelta(days=offset)
        available = 6 if offset < 7 else 2
        inventory_rows.append(
            DailyInventory(
                room_type_id=deluxe.id,
                stay_date=stay_date,
                available_rooms=available,
            )
        )
    db.add_all(inventory_rows)
    db.commit()


def _ensure_booking_rule_columns() -> None:
    """Safely add booking business-rule columns if upgrading an existing database."""
    insp = inspect(engine)
    if "bookings" not in insp.get_table_names():
        return
    existing_cols = {col["name"] for col in insp.get_columns("bookings")}
    alters = [
        ("payment_status", "ALTER TABLE bookings ADD COLUMN payment_status VARCHAR(30) NOT NULL DEFAULT 'unpaid'"),
        ("is_tentative", "ALTER TABLE bookings ADD COLUMN is_tentative TINYINT(1) NOT NULL DEFAULT 0"),
        ("tentative_expires_at", "ALTER TABLE bookings ADD COLUMN tentative_expires_at DATETIME NULL"),
        ("inventory_deducted", "ALTER TABLE bookings ADD COLUMN inventory_deducted TINYINT(1) NOT NULL DEFAULT 0"),
        ("inventory_restored", "ALTER TABLE bookings ADD COLUMN inventory_restored TINYINT(1) NOT NULL DEFAULT 0"),
    ]
    missing_sql = [sql for col_name, sql in alters if col_name not in existing_cols]
    if not missing_sql:
        return
    with engine.begin() as conn:
        for sql in missing_sql:
            conn.execute(text(sql))


def _ensure_restriction_columns() -> None:
    """Safely add Aiosell rate-restriction columns to daily_restrictions if missing."""
    insp = inspect(engine)
    if "daily_restrictions" not in insp.get_table_names():
        return
    existing_cols = {col["name"] for col in insp.get_columns("daily_restrictions")}
    alters = [
        ("min_stay_arrival", "ALTER TABLE daily_restrictions ADD COLUMN min_stay_arrival INT NULL"),
        ("max_stay_arrival", "ALTER TABLE daily_restrictions ADD COLUMN max_stay_arrival INT NULL"),
        ("exact_stay_arrival", "ALTER TABLE daily_restrictions ADD COLUMN exact_stay_arrival INT NULL"),
        (
            "min_advance_reservation",
            "ALTER TABLE daily_restrictions ADD COLUMN min_advance_reservation INT NULL",
        ),
        (
            "max_advance_reservation",
            "ALTER TABLE daily_restrictions ADD COLUMN max_advance_reservation INT NULL",
        ),
    ]
    missing_sql = [sql for col_name, sql in alters if col_name not in existing_cols]
    if not missing_sql:
        return
    with engine.begin() as conn:
        for sql in missing_sql:
            conn.execute(text(sql))


def _seed_initial_admin_from_env(db: Session) -> None:
    """Optionally seed initial active Super Admin if configured via environment variables."""
    if not settings.initial_admin_email or not settings.initial_admin_password:
        return
    existing_admin = db.scalar(
        select(User).where(User.role.in_(("SUPER_ADMIN", "super_admin"))).limit(1)
    )
    if existing_admin is not None:
        return
    email_clean = settings.initial_admin_email.strip().lower()
    username_clean = email_clean.split("@", 1)[0][:80]
    prop = db.scalar(select(Property).order_by(Property.id).limit(1))
    db.add(
        User(
            property_id=prop.id if prop else None,
            full_name="AIHMS Super Admin",
            username=username_clean,
            email=email_clean,
            phone_number="",
            password_hash=hash_password(settings.initial_admin_password),
            role="SUPER_ADMIN",
            permissions_json=ROLE_DEFAULT_PERMISSIONS["SUPER_ADMIN"],
            account_status="active",
        )
    )
    db.commit()


def _ensure_property_columns() -> None:
    """Safely add external_hotel_id and is_active columns to properties if missing."""
    insp = inspect(engine)
    if not insp.has_table("properties"):
        return
    existing_cols = {col["name"] for col in insp.get_columns("properties")}
    with engine.begin() as conn:
        if "external_hotel_id" not in existing_cols:
            conn.execute(text("ALTER TABLE properties ADD COLUMN external_hotel_id VARCHAR(100) NULL"))
        if "is_active" not in existing_cols:
            conn.execute(text("ALTER TABLE properties ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE"))
        indexes = {idx["name"] for idx in insp.get_indexes("properties")}
        if "uq_properties_external_hotel_id" not in indexes:
            conn.execute(text("ALTER TABLE properties ADD UNIQUE INDEX uq_properties_external_hotel_id (external_hotel_id)"))


def init_and_seed() -> None:
    """Create tables if missing and run initial seeding."""
    Base.metadata.create_all(bind=engine)
    _ensure_property_columns()
    _ensure_booking_rule_columns()
    _ensure_restriction_columns()
    with SessionLocal() as db:
        seed_database(db)
        _seed_initial_admin_from_env(db)


if __name__ == "__main__":
    init_and_seed()
    print("Database tables verified and seed data initialized.")

"""SQLAlchemy ORM models for properties, rooms, rate plans, inventory, and rates."""

from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (
    BigInteger,
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Property(Base):
    """Hotel property metadata."""

    __tablename__ = "properties"

    id: Mapped[int] = mapped_column("property_id", Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    property_code: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    property_type: Mapped[str] = mapped_column(String(40), nullable=False, default="hotel")
    category: Mapped[str] = mapped_column(String(60), nullable=False, default="Hotel")
    onboarding_status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    address_line1: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    total_rooms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    user_initial: Mapped[str] = mapped_column(String(2), nullable=False, default="H")
    external_hotel_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    room_types: Mapped[list["RoomType"]] = relationship(
        back_populates="property", cascade="all, delete-orphan", order_by="RoomType.sort_order"
    )


class RoomType(Base):
    """Room category with total physical inventory."""

    __tablename__ = "room_types"
    __table_args__ = (UniqueConstraint("property_id", "code", name="uq_room_types_property_code"),)

    id: Mapped[int] = mapped_column("room_type_id", Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    room_type_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    total_rooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_inventory: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_guests: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    included_adults: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    extra_adult_rate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rack_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    sort_order: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)

    property: Mapped["Property"] = relationship(back_populates="room_types")
    rate_plans: Mapped[list["RatePlan"]] = relationship(
        back_populates="room_type", cascade="all, delete-orphan", order_by="RatePlan.sort_order"
    )
    daily_inventory: Mapped[list["DailyInventory"]] = relationship(
        back_populates="room_type", cascade="all, delete-orphan"
    )
    physical_rooms: Mapped[list["PhysicalRoom"]] = relationship(
        back_populates="room_type", cascade="all, delete-orphan"
    )


class PhysicalRoom(Base):
    """Individual physical room unit assigned to a property and room type."""

    __tablename__ = "physical_rooms"
    __table_args__ = (UniqueConstraint("property_id", "room_number", name="uq_property_room_num"),)

    id: Mapped[int] = mapped_column("room_id", Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False)
    room_type_id: Mapped[int] = mapped_column(ForeignKey("room_types.room_type_id", ondelete="CASCADE"), nullable=False)
    floor_label: Mapped[str | None] = mapped_column(String(20), nullable=True)
    room_number: Mapped[str] = mapped_column(String(20), nullable=False)
    housekeeping_status: Mapped[str] = mapped_column(String(20), nullable=False, default="clean")

    room_type: Mapped["RoomType"] = relationship(back_populates="physical_rooms")


class RatePlan(Base):
    """Sellable rate plan under a room type."""

    __tablename__ = "rate_plans"
    __table_args__ = (UniqueConstraint("room_type_id", "code", name="uq_rate_plans_room_code"),)

    id: Mapped[int] = mapped_column("rate_plan_id", Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False, default=1)
    room_type_id: Mapped[int] = mapped_column(ForeignKey("room_types.room_type_id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    rate_plan_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    meal_plan: Mapped[str | None] = mapped_column(String(20), nullable=True)
    meal_inclusions: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_bold: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    sort_order: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)

    room_type: Mapped["RoomType"] = relationship(back_populates="rate_plans")
    daily_rates: Mapped[list["DailyRate"]] = relationship(
        back_populates="rate_plan", cascade="all, delete-orphan"
    )


class DailyInventory(Base):
    """Per-date available room count for a room type."""

    __tablename__ = "daily_inventory"
    __table_args__ = (UniqueConstraint("room_type_id", "stay_date", name="uq_daily_inventory_room_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_type_id: Mapped[int] = mapped_column(ForeignKey("room_types.room_type_id", ondelete="CASCADE"), nullable=False)
    stay_date: Mapped[date] = mapped_column(Date, nullable=False)
    available_rooms: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    room_type: Mapped["RoomType"] = relationship(back_populates="daily_inventory")


class DailyRate(Base):
    """Per-date published rate override for a rate plan."""

    __tablename__ = "daily_rates"
    __table_args__ = (UniqueConstraint("rate_plan_id", "stay_date", name="uq_daily_rates_plan_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rate_plan_id: Mapped[int] = mapped_column(ForeignKey("rate_plans.rate_plan_id", ondelete="CASCADE"), nullable=False)
    stay_date: Mapped[date] = mapped_column(Date, nullable=False)
    rate: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    rate_plan: Mapped["RatePlan"] = relationship(back_populates="daily_rates")


class DailyRestriction(Base):
    """Per-date booking restrictions for a rate plan."""

    __tablename__ = "daily_restrictions"
    __table_args__ = (
        UniqueConstraint("rate_plan_id", "stay_date", name="uq_daily_restrictions_plan_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rate_plan_id: Mapped[int] = mapped_column(
        ForeignKey("rate_plans.rate_plan_id", ondelete="CASCADE"), nullable=False
    )
    stay_date: Mapped[date] = mapped_column(Date, nullable=False)
    stop_sell: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    min_stay: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_stay_arrival: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_stay: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_stay_arrival: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exact_stay_arrival: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_advance_reservation: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_advance_reservation: Mapped[int | None] = mapped_column(Integer, nullable=True)
    closed_to_arrival: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    closed_to_departure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    rate_plan: Mapped["RatePlan"] = relationship()


class DailyInventoryRestriction(Base):
    """Per-date inventory restrictions for a room type."""

    __tablename__ = "daily_inventory_restrictions"
    __table_args__ = (
        UniqueConstraint("room_type_id", "stay_date", name="uq_daily_inv_restrictions_room_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_type_id: Mapped[int] = mapped_column(
        ForeignKey("room_types.room_type_id", ondelete="CASCADE"), nullable=False
    )
    stay_date: Mapped[date] = mapped_column(Date, nullable=False)
    stop_sell: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    closed_to_arrival: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    closed_to_departure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    min_stay: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_stay: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    room_type: Mapped["RoomType"] = relationship()


class RatePublishLog(Base):
    """Audit log recorded whenever rates are published."""

    __tablename__ = "rate_publish_logs"
    __table_args__ = (
        Index("idx_rate_publish_logs_prop_time", "property_id", "published_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False)
    updated_count: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_json: Mapped[list] = mapped_column(JSON, nullable=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class Booking(Base):
    """Reservation record displayed and managed on the Live Bookings page."""

    __tablename__ = "bookings"
    __table_args__ = (
        Index("idx_bookings_tentative_expiry", "is_tentative", "state", "tentative_expires_at"),
        Index("idx_bookings_prop_booked_on", "property_id", "booked_on"),
        Index("idx_bookings_prop_state_booked", "property_id", "state", "booked_on"),
        Index("idx_bookings_prop_checkin", "property_id", "checkin_date"),
        Index("idx_bookings_prop_checkout", "property_id", "checkout_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False
    )
    room_type_id: Mapped[int] = mapped_column(
        ForeignKey("room_types.room_type_id", ondelete="RESTRICT"), nullable=False
    )
    rate_plan_id: Mapped[int] = mapped_column(
        ForeignKey("rate_plans.rate_plan_id", ondelete="RESTRICT"), nullable=False
    )
    booking_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    channel: Mapped[str] = mapped_column(String(60), nullable=False)
    business_segment: Mapped[str] = mapped_column(String(60), nullable=False, default="Direct")
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    customer_phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    payment_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="Postpaid")
    state: Mapped[str] = mapped_column(String(20), nullable=False, default="new")
    booked_on: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
    checkin_date: Mapped[date] = mapped_column(Date, nullable=False)
    checkout_date: Mapped[date] = mapped_column(Date, nullable=False)
    num_room_nights: Mapped[int] = mapped_column(Integer, nullable=False)
    num_rooms: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    pax: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    meal_plan: Mapped[str] = mapped_column(String(20), nullable=False, default="CP")
    occupancy_code: Mapped[str] = mapped_column(String(20), nullable=False, default="S")
    total_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    amount_before_tax: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    tax: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    amount_after_tax: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    commission: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    commission_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    net_before_tax: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    net_after_tax: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    tds: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    tcs: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    to_be_paid_by_customer: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    ota_to_pay_hotel: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    hotel_to_pay_ota: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    extra_charges: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    booked_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    address_line1: Mapped[str | None] = mapped_column(String(200), nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    partial_payment_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    partial_payment_mode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    partial_payment_company: Mapped[str | None] = mapped_column(String(120), nullable=True)
    partial_payment_comments: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expiration_mins: Mapped[int | None] = mapped_column(Integer, nullable=True)
    special_requests: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unpaid")
    is_tentative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tentative_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    booking_through: Mapped[str | None] = mapped_column(String(40), nullable=True)
    inventory_deducted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    inventory_restored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    property: Mapped["Property"] = relationship()
    room_type: Mapped["RoomType"] = relationship()
    rate_plan: Mapped["RatePlan"] = relationship()


class HotelSetting(Base):
    """Extended property configuration for Settings -> Hotel, Bookings, and Rateplan Config."""

    __tablename__ = "hotel_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False, unique=True
    )
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    state: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    country_code: Mapped[str] = mapped_column(String(10), nullable=False, default="IN")
    pin_code: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    google_map_location: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    timezone: Mapped[str] = mapped_column(String(60), nullable=False, default="Asia/Kolkata")
    latitude: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    longitude: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    website: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    google_review_link: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    account_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    account_no: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    ifsc_code: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    show_ota_breakup: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    delink_base_rate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    whatsapp_connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class RatePlanConfig(Base):
    """Additional rate plan display & derivation metadata for Settings -> RatePlans."""

    __tablename__ = "rate_plan_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rate_plan_id: Mapped[int] = mapped_column(
        ForeignKey("rate_plans.rate_plan_id", ondelete="CASCADE"), nullable=False, unique=True
    )
    colour_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    num_meals: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    increment_amt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ratio: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=1)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class UserAccount(Base):
    """Property user account for Navbar profile and password changes."""

    __tablename__ = "user_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False, unique=True
    )
    username: Mapped[str] = mapped_column(String(80), nullable=False, default="demo_aihms")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )



class User(Base):
    """Authenticated AIHMS central user account with RBAC role, status, and Argon2 hash."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("legacy_source_table", "legacy_source_id", name="uq_users_legacy_source"),
        Index("idx_users_role_status", "role", "account_status"),
    )

    id: Mapped[int] = mapped_column(
        "user_id",
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        primary_key=True,
        autoincrement=True,
    )
    property_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="SET NULL"),
        nullable=True,
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    username: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    phone_number: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(20), nullable=False, default="", deferred=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="HOTEL_USER")
    legacy_role: Mapped[str | None] = mapped_column(String(30), nullable=True, deferred=True)
    permissions_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    account_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_property_assignment: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0"), deferred=True
    )
    platform_role_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("platform_roles.id", ondelete="RESTRICT"), nullable=True, index=True, deferred=True
    )
    hotel_role_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("hotel_roles.id", ondelete="RESTRICT"), nullable=True, index=True, deferred=True
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
        deferred=True,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, deferred=True)
    legacy_source_table: Mapped[str | None] = mapped_column(String(32), nullable=True, deferred=True)
    legacy_source_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"), nullable=True, deferred=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )



class AuthSession(Base):
    """Server-side JWT session registry enabling immediate revocation on logout/reset."""

    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("idx_auth_sessions_user_revoked", "user_id", "revoked_at"),
        Index("idx_auth_sessions_scope", "session_scope", "revoked_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    jti: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=True,
    )
    super_admin_user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("super_admin_users.id", ondelete="CASCADE"),
        nullable=True,
    )
    session_scope: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'core'"), deferred=True
    )
    user_source: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'users'")
    )
    property_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="RESTRICT"),
        nullable=True,
        deferred=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class HotelOwnership(Base):
    """Authoritative multi-hotel ownership mapping between HOTEL_OWNER users and properties."""

    __tablename__ = "hotel_ownerships"
    __table_args__ = (
        UniqueConstraint("user_id", "property_id", name="uq_hotel_ownerships_user_prop"),
        Index("idx_hotel_ownerships_prop", "property_id"),
        Index("idx_hotel_ownerships_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    property_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="RESTRICT"),
        nullable=False,
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )



class UserPermissionOverride(Base):
    """Per-user permission grant/revoke override for central ADMIN and HOTEL_USER accounts."""

    __tablename__ = "user_permission_overrides"
    __table_args__ = (
        UniqueConstraint("user_id", "system_scope", "permission_code", name="uq_user_perm_override"),
        Index("idx_user_perm_override_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    system_scope: Mapped[str] = mapped_column(String(20), nullable=False)  # 'platform' | 'hotel'
    permission_code: Mapped[str] = mapped_column(String(80), nullable=False)
    effect: Mapped[str] = mapped_column(String(10), nullable=False)  # 'grant' | 'revoke'
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class OnboardingInvitation(Base):
    """Hashed single-use hotel onboarding invitation generated by Super Admin."""

    __tablename__ = "onboarding_invitations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    created_by_user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    property_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("properties.property_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class PasswordResetToken(Base):
    """Hashed single-use password reset token with short expiration."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


# ---------------------------------------------------------------------------
# SYSTEM A: Platform Sub-User Management (Super Admin only)
# ---------------------------------------------------------------------------


class PlatformPermission(Base):
    """Catalog of granular module.action permissions for Platform Sub-Users."""

    __tablename__ = "platform_permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    module: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")


class PlatformRole(Base):
    """Custom role created by Super Admin for Platform Sub-Users."""

    __tablename__ = "platform_roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    role_permissions: Mapped[list["PlatformRolePermission"]] = relationship(
        back_populates="role", cascade="all, delete-orphan"
    )
    sub_users: Mapped[list["PlatformSubUser"]] = relationship(back_populates="role")


class PlatformRolePermission(Base):
    """Permission assignments for a PlatformRole."""

    __tablename__ = "platform_role_permissions"
    __table_args__ = (UniqueConstraint("role_id", "permission_id", name="uq_platform_role_perm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("platform_roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    permission_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("platform_permissions.id", ondelete="CASCADE"), nullable=False, index=True
    )

    role: Mapped["PlatformRole"] = relationship(back_populates="role_permissions")
    permission: Mapped["PlatformPermission"] = relationship()


class PlatformSubUser(Base):
    """Internal company employee account managed exclusively by Super Admin."""

    __tablename__ = "platform_sub_users"
    __table_args__ = (
        Index("idx_platform_sub_users_role_status", "role_id", "account_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("platform_roles.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    username: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    phone_number: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    account_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    role: Mapped["PlatformRole"] = relationship(back_populates="sub_users")
    user_permissions: Mapped[list["PlatformUserPermission"]] = relationship(
        back_populates="sub_user", cascade="all, delete-orphan"
    )


class PlatformUserPermission(Base):
    """Per-user permission grant/revoke override for a PlatformSubUser."""

    __tablename__ = "platform_user_permissions"
    __table_args__ = (UniqueConstraint("sub_user_id", "permission_id", name="uq_platform_user_perm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sub_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("platform_sub_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    permission_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("platform_permissions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    effect: Mapped[str] = mapped_column(String(10), nullable=False)  # 'grant' | 'revoke'

    sub_user: Mapped["PlatformSubUser"] = relationship(back_populates="user_permissions")
    permission: Mapped["PlatformPermission"] = relationship()


class PlatformAuthSession(Base):
    """Server-side JWT session registry for Platform Sub-Users."""

    __tablename__ = "platform_auth_sessions"
    __table_args__ = (Index("idx_platform_auth_sessions_user_revoked", "sub_user_id", "revoked_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    jti: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    sub_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("platform_sub_users.id", ondelete="CASCADE"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


# ---------------------------------------------------------------------------
# SYSTEM B: Hotel Sub-User Management (Hotel Owner only, strictly scoped)
# ---------------------------------------------------------------------------


class HotelPermission(Base):
    """Catalog of granular module.action permissions for Hotel Sub-Users."""

    __tablename__ = "hotel_permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    module: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")


class HotelRole(Base):
    """Property-scoped custom role created by the respective Hotel Owner."""

    __tablename__ = "hotel_roles"
    __table_args__ = (UniqueConstraint("property_id", "slug", name="uq_hotel_roles_prop_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("properties.property_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    role_permissions: Mapped[list["HotelRolePermission"]] = relationship(
        back_populates="role", cascade="all, delete-orphan"
    )
    sub_users: Mapped[list["HotelSubUser"]] = relationship(back_populates="role")


class HotelRolePermission(Base):
    """Permission assignments for a HotelRole."""

    __tablename__ = "hotel_role_permissions"
    __table_args__ = (UniqueConstraint("role_id", "permission_id", name="uq_hotel_role_perm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("hotel_roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    permission_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("hotel_permissions.id", ondelete="CASCADE"), nullable=False, index=True
    )

    role: Mapped["HotelRole"] = relationship(back_populates="role_permissions")
    permission: Mapped["HotelPermission"] = relationship()


class HotelSubUser(Base):
    """Hotel employee account managed exclusively by the respective Hotel Owner."""

    __tablename__ = "hotel_sub_users"
    __table_args__ = (
        UniqueConstraint("id", "property_id", name="uq_hotel_sub_users_id_prop"),
        Index("idx_hotel_sub_users_prop_status", "property_id", "account_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("properties.property_id", ondelete="RESTRICT"), nullable=False
    )
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("hotel_roles.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    username: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    phone_number: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    account_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    designation: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    role: Mapped["HotelRole"] = relationship(back_populates="sub_users")
    user_permissions: Mapped[list["HotelUserPermission"]] = relationship(
        back_populates="sub_user", cascade="all, delete-orphan"
    )


class HotelUserPermission(Base):
    """Per-user permission grant/revoke override for a HotelSubUser."""

    __tablename__ = "hotel_user_permissions"
    __table_args__ = (UniqueConstraint("sub_user_id", "permission_id", name="uq_hotel_user_perm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sub_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("hotel_sub_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    permission_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("hotel_permissions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    effect: Mapped[str] = mapped_column(String(10), nullable=False)  # 'grant' | 'revoke'

    sub_user: Mapped["HotelSubUser"] = relationship(back_populates="user_permissions")
    permission: Mapped["HotelPermission"] = relationship()


class HotelAuthSession(Base):
    """Server-side JWT session registry for Hotel Sub-Users with composite property FK."""

    __tablename__ = "hotel_auth_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["sub_user_id", "property_id"],
            ["hotel_sub_users.id", "hotel_sub_users.property_id"],
            name="fk_hotel_auth_sessions_user_prop",
            ondelete="CASCADE",
        ),
        Index("idx_hotel_auth_sessions_user_revoked", "sub_user_id", "revoked_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    jti: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    sub_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    property_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("properties.property_id", ondelete="RESTRICT"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class SubUserAuditLog(Base):
    """Append-only audit log for Platform & Hotel Sub-User management and auth events."""

    __tablename__ = "sub_user_audit_logs"
    __table_args__ = (
        Index("idx_sub_user_audit_scope_prop_time", "system_scope", "property_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    system_scope: Mapped[str] = mapped_column(String(20), nullable=False)  # 'platform' | 'hotel'
    property_id: Mapped[int | None] = mapped_column(BIGINT(unsigned=True), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_identifier: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class RoomBlock(Base):
    """Inventory block record removing rooms from sale for maintenance/renovation/owner use."""

    __tablename__ = "room_blocks"
    __table_args__ = (
        Index("idx_room_blocks_prop_room_dates", "property_id", "room_type_id", "status", "start_date", "end_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="RESTRICT"),
        nullable=False,
    )
    room_type_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("room_types.room_type_id", ondelete="CASCADE"),
        nullable=False,
    )
    physical_room_id: Mapped[int | None] = mapped_column(
        ForeignKey("physical_rooms.room_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(String(40), nullable=False, default="Maintenance")
    notes: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_by_user_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    released_by_user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    room_type: Mapped["RoomType"] = relationship()


class BookingEngineSettings(Base):
    """Property-scoped public Booking Engine CMS content, media, and appearance."""

    __tablename__ = "booking_engine_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    hotel_name_override: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    tagline: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    about_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    logo_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    banner_image_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    banner_title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    banner_subtitle: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    banner_cta_text: Mapped[str] = mapped_column(String(80), nullable=False, default="Book Now")
    gallery_json: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    amenities_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    room_content_json: Mapped[dict[str, dict] | None] = mapped_column(JSON, nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    contact_email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    address_override: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    location_notes: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    check_in_time: Mapped[str] = mapped_column(String(40), nullable=False, default="2:00 PM")
    check_out_time: Mapped[str] = mapped_column(String(40), nullable=False, default="12:00 PM")
    cancellation_policy: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hotel_policies: Mapped[str] = mapped_column(Text, nullable=False, default="")
    theme_color: Mapped[str] = mapped_column(String(20), nullable=False, default="#b4882b")
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


    property: Mapped["Property"] = relationship()


class OtaCredential(Base):
    """Property-scoped OTA portal credentials encrypted at rest."""

    __tablename__ = "ota_credentials"

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        primary_key=True,
        autoincrement=True,
    )
    property_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel_name: Mapped[str] = mapped_column(String(100), nullable=False)
    hotel_id_code: Mapped[str] = mapped_column(String(100), nullable=False)
    username: Mapped[str] = mapped_column(String(160), nullable=False)
    password_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    portal_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class OtaRoomMapping(Base):
    """Maps AIHMS room types to OTA room types per property and channel."""

    __tablename__ = "ota_room_mappings"
    __table_args__ = (
        UniqueConstraint("property_id", "room_type_id", "channel_name", name="uq_ota_room_map"),
    )

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        primary_key=True,
        autoincrement=True,
    )
    property_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_type_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("room_types.room_type_id", ondelete="CASCADE"),
        nullable=False,
    )
    physical_room_id: Mapped[int | None] = mapped_column(
        ForeignKey("physical_rooms.room_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    channel_name: Mapped[str] = mapped_column(String(100), nullable=False)
    ota_room_id: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    ota_room_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class OtaRatePlanMapping(Base):
    """Maps AIHMS rate plans to OTA rate plans per property and channel."""

    __tablename__ = "ota_rate_plan_mappings"
    __table_args__ = (
        UniqueConstraint("property_id", "rate_plan_id", "channel_name", name="uq_ota_rp_map"),
    )

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        primary_key=True,
        autoincrement=True,
    )
    property_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("properties.property_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rate_plan_id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("rate_plans.rate_plan_id", ondelete="CASCADE"),
        nullable=False,
    )
    channel_name: Mapped[str] = mapped_column(String(100), nullable=False)
    ota_rate_plan_id: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    ota_rate_plan_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class SuperAdminUser(Base):
    """Unified platform-level SUPER_ADMIN and ADMIN accounts."""

    __tablename__ = "super_admin_users"

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        primary_key=True,
        autoincrement=True,
    )
    legacy_user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        nullable=True,
        unique=True,
    )
    legacy_platform_sub_user_id: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        nullable=True,
        unique=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    username: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    phone_number: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    designation: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    permissions_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="ADMIN")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    created_by: Mapped[int | None] = mapped_column(
        Integer().with_variant(BIGINT(unsigned=True), "mysql", "mariadb"),
        ForeignKey("super_admin_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    @property
    def full_name(self) -> str:
        return self.name

    @property
    def account_status(self) -> str:
        return self.status


class ReservationRemark(Base):
    """Append-only / versioned remarks history for a booking."""

    __tablename__ = "reservation_remarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False, index=True
    )
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_remark_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    remark_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class ReservationGuest(Base):
    """Occupied guest details (supports multiple guests per reservation)."""

    __tablename__ = "reservation_guests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False, index=True
    )
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    guest_type: Mapped[str] = mapped_column(String(20), nullable=False, default="adult")
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    phone_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    photo_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    photo_consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class GuestIdDocument(Base):
    """Private identity proof metadata for an occupied guest."""

    __tablename__ = "guest_id_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False, index=True
    )
    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    guest_id: Mapped[int] = mapped_column(
        ForeignKey("reservation_guests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doc_type: Mapped[str] = mapped_column(String(40), nullable=False)
    doc_number_masked: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consent_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    uploaded_by_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class HotelSubscription(Base):
    """Per-hotel subscription record initialized on first successful hotel login."""

    __tablename__ = "hotel_subscriptions"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.property_id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_by_user_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class HotelSubscriptionAuditLog(Base):
    """Immutable audit log of hotel subscription creations, activations, extensions, and status changes."""

    __tablename__ = "hotel_subscription_audit_logs"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        ForeignKey("hotel_subscriptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    property_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    new_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    previous_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    changed_by_user_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    changed_by_identifier: Mapped[str | None] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

"""Regression tests for GET /api/hotel-admin/dashboard (owner_dashboard)."""

import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import Booking, Property, RatePlan, RoomType, User
from app.routers.hotel_admin import _resolve_owner_property, owner_dashboard
from app.security import hash_password


def _make_sqlite_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS ota_channels (
                channel_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL
            )
            """
        )
        conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS reservations (
                reservation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_reference TEXT,
                property_id INTEGER NOT NULL,
                channel_id INTEGER,
                guest_name TEXT,
                guest_email TEXT,
                guest_phone TEXT,
                check_in_date TEXT,
                check_out_date TEXT,
                nights INTEGER,
                total_adults INTEGER,
                total_children INTEGER,
                gross_total_amount REAL,
                ota_commission_amount REAL,
                net_property_revenue REAL,
                payment_mode TEXT,
                payment_status TEXT,
                booking_status TEXT,
                created_at TEXT
            )
            """
        )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class TestHotelAdminDashboard(unittest.TestCase):
    def setUp(self):
        self.SessionLocal = _make_sqlite_db()
        with self.SessionLocal() as db:
            self.owner1 = User(
                username="owner1_dash",
                email="owner1_dash@example.com",
                password_hash=hash_password("Pass1234!"),
                full_name="Owner One",
                role="hotel_owner",
                account_status="active",
            )
            self.owner2 = User(
                username="owner2_dash",
                email="owner2_dash@example.com",
                password_hash=hash_password("Pass1234!"),
                full_name="Owner Two",
                role="hotel_owner",
                account_status="active",
            )
            self.staff = User(
                username="staff_dash",
                email="staff_dash@example.com",
                password_hash=hash_password("Pass1234!"),
                full_name="Staff User",
                role="staff",
                account_status="active",
            )
            db.add_all([self.owner1, self.owner2, self.staff])
            db.flush()

            self.prop1 = Property(
                name="Owner 1 Hotel",
                property_code="O1H",
                slug="owner-1-hotel",
                city="Kochi",
                state="KL",
                property_type="Hotel",
                category="Hotel",
                owner_id=self.owner1.id,
                is_active=True,
                onboarding_status="completed",
            )
            self.prop2 = Property(
                name="Owner 2 Hotel",
                property_code="O2H",
                slug="owner-2-hotel",
                city="Goa",
                state="GA",
                property_type="Hotel",
                category="Hotel",
                owner_id=self.owner2.id,
                is_active=True,
                onboarding_status="completed",
            )
            db.add_all([self.prop1, self.prop2])
            db.flush()

            self.rt1 = RoomType(
                property_id=self.prop1.id,
                code="DLX",
                name="Deluxe",
                total_rooms=10,
                total_inventory=10,
            )
            self.rt2 = RoomType(
                property_id=self.prop2.id,
                code="STE",
                name="Suite",
                total_rooms=5,
                total_inventory=5,
            )
            db.add_all([self.rt1, self.rt2])
            db.flush()

            self.rp1 = RatePlan(property_id=self.prop1.id, room_type_id=self.rt1.id, code="CP", name="CP")
            self.rp2 = RatePlan(property_id=self.prop2.id, room_type_id=self.rt2.id, code="EP", name="EP")
            db.add_all([self.rp1, self.rp2])
            db.flush()

            self.owner1_id = self.owner1.id
            self.owner2_id = self.owner2.id
            self.staff_id = self.staff.id
            self.prop1_id = self.prop1.id
            self.prop2_id = self.prop2.id
            self.rt1_id = self.rt1.id
            self.rp1_id = self.rp1.id
            self.rt2_id = self.rt2.id
            self.rp2_id = self.rp2.id
            db.commit()

    def test_owner_dashboard_with_zero_bookings_succeeds(self):
        with self.SessionLocal() as db:
            owner1 = db.get(User, self.owner1_id)
            prop1 = db.get(Property, self.prop1_id)
            res = owner_dashboard(property_id=None, ctx=(owner1, prop1), db=db)

        self.assertEqual(res["property"]["id"], self.prop1_id)
        self.assertEqual(res["summary"]["total_rooms"], 10)
        self.assertEqual(res["summary"]["total_bookings"], 0)
        self.assertEqual(res["summary"]["total_revenue"], 0.0)
        self.assertEqual(res["recent_bookings"], [])

    def test_owner_dashboard_scoped_and_includes_live_and_legacy(self):
        now = datetime.now(timezone.utc)
        today = date.today()
        with self.SessionLocal() as db:
            # 1 live booking on prop1, 1 live booking on prop2 (must stay isolated)
            db.add(
                Booking(
                    booking_id="BK-P1-1",
                    property_id=self.prop1_id,
                    room_type_id=self.rt1_id,
                    rate_plan_id=self.rp1_id,
                    customer_name="Alice",
                    channel="Direct",
                    state="confirmed",
                    checkin_date=today,
                    checkout_date=today + timedelta(days=2),
                    booked_on=now,
                    last_updated_at=now,
                    num_room_nights=2,
                    num_rooms=1,
                    pax=2,
                    total_price=Decimal("4000.00"),
                    amount_before_tax=Decimal("3500.00"),
                    tax=Decimal("500.00"),
                    amount_after_tax=Decimal("4000.00"),
                    net_before_tax=Decimal("3500.00"),
                    net_after_tax=Decimal("4000.00"),
                )
            )
            db.add(
                Booking(
                    booking_id="BK-P2-1",
                    property_id=self.prop2_id,
                    room_type_id=self.rt2_id,
                    rate_plan_id=self.rp2_id,
                    customer_name="Bob Other Property",
                    channel="Direct",
                    state="confirmed",
                    checkin_date=today,
                    checkout_date=today + timedelta(days=1),
                    booked_on=now,
                    last_updated_at=now,
                    num_room_nights=1,
                    num_rooms=1,
                    pax=1,
                    total_price=Decimal("9999.00"),
                    amount_before_tax=Decimal("9000.00"),
                    tax=Decimal("999.00"),
                    amount_after_tax=Decimal("9999.00"),
                    net_before_tax=Decimal("9000.00"),
                    net_after_tax=Decimal("9999.00"),
                )
            )
            db.execute(
                __import__("sqlalchemy").text(
                    """
                    INSERT INTO reservations (
                        booking_reference, property_id, guest_name, check_in_date, check_out_date,
                        nights, total_adults, total_children, gross_total_amount,
                        ota_commission_amount, net_property_revenue, payment_status, booking_status, created_at
                    ) VALUES (
                        'RES-P1-1', :pid, 'Legacy Guest', '2026-12-15', '2026-12-16',
                        1, 2, 0, 1500.0, 0.0, 1500.0, 'paid', 'confirmed', '2026-12-14 10:00:00'
                    )
                    """
                ),
                {"pid": self.prop1_id},
            )
            db.commit()

            owner1 = db.get(User, self.owner1_id)
            prop1 = db.get(Property, self.prop1_id)
            res = owner_dashboard(property_id=None, ctx=(owner1, prop1), db=db)

        self.assertEqual(res["summary"]["total_bookings"], 2)
        self.assertEqual(res["summary"]["total_revenue"], 5500.0)
        self.assertEqual(len(res["recent_bookings"]), 2)
        self.assertEqual(res["recent_bookings"][0]["id"], "bk-1")
        self.assertEqual(res["recent_bookings"][1]["id"], "res-1")

    def test_unauthorized_user_and_cross_property_access_rejected(self):
        req = SimpleNamespace(cookies={}, headers={})
        with self.SessionLocal() as db:
            staff = db.get(User, self.staff_id)
            with self.assertRaises(HTTPException) as ctx_staff:
                _resolve_owner_property(request=req, property_id=None, session_ctx=(staff, None), db=db)
            self.assertEqual(ctx_staff.exception.status_code, 403)

            owner1 = db.get(User, self.owner1_id)
            prop1 = db.get(Property, self.prop1_id)
            with self.assertRaises(HTTPException) as ctx_prop:
                owner_dashboard(property_id=self.prop2_id, ctx=(owner1, prop1), db=db)
            self.assertEqual(ctx_prop.exception.status_code, 403)

    def test_owner_dashboard_kpis_tasks_and_todays_bookings_table(self):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        now_utc = datetime.now(timezone.utc)
        try:
            ist_tz = ZoneInfo("Asia/Kolkata")
        except ZoneInfoNotFoundError:
            ist_tz = timezone(timedelta(hours=5, minutes=30))
        today_ist = now_utc.astimezone(ist_tz).date()
        with self.SessionLocal() as db:
            # Confirmed booking booked today, checking in today
            db.add(
                Booking(
                    booking_id="BK-KPI-1",
                    property_id=self.prop1_id,
                    room_type_id=self.rt1_id,
                    rate_plan_id=self.rp1_id,
                    customer_name="Today Guest",
                    channel="Booking Engine",
                    state="confirmed",
                    checkin_date=today_ist,
                    checkout_date=today_ist + timedelta(days=2),
                    booked_on=now_utc,
                    last_updated_at=now_utc,
                    num_room_nights=2,
                    num_rooms=1,
                    pax=2,
                    total_price=Decimal("3200.00"),
                    amount_before_tax=Decimal("2800.00"),
                    tax=Decimal("400.00"),
                    amount_after_tax=Decimal("3200.00"),
                    net_before_tax=Decimal("2800.00"),
                    net_after_tax=Decimal("3200.00"),
                )
            )
            # Checked-in booking checking out today
            db.add(
                Booking(
                    booking_id="BK-KPI-2",
                    property_id=self.prop1_id,
                    room_type_id=self.rt1_id,
                    rate_plan_id=self.rp1_id,
                    customer_name="Checkout Guest",
                    channel="Direct",
                    state="checked_in",
                    checkin_date=today_ist - timedelta(days=1),
                    checkout_date=today_ist,
                    booked_on=now_utc - timedelta(days=1),
                    last_updated_at=now_utc,
                    num_room_nights=1,
                    num_rooms=1,
                    pax=1,
                    total_price=Decimal("1800.00"),
                    amount_before_tax=Decimal("1600.00"),
                    tax=Decimal("200.00"),
                    amount_after_tax=Decimal("1800.00"),
                    net_before_tax=Decimal("1600.00"),
                    net_after_tax=Decimal("1800.00"),
                )
            )
            # Cancelled booking today must be excluded from all KPIs
            db.add(
                Booking(
                    booking_id="BK-KPI-CANCEL",
                    property_id=self.prop1_id,
                    room_type_id=self.rt1_id,
                    rate_plan_id=self.rp1_id,
                    customer_name="Cancelled Guest",
                    channel="Direct",
                    state="cancelled",
                    checkin_date=today_ist,
                    checkout_date=today_ist + timedelta(days=1),
                    booked_on=now_utc,
                    last_updated_at=now_utc,
                    num_room_nights=1,
                    num_rooms=1,
                    pax=1,
                    total_price=Decimal("5000.00"),
                    amount_before_tax=Decimal("4500.00"),
                    tax=Decimal("500.00"),
                    amount_after_tax=Decimal("5000.00"),
                    net_before_tax=Decimal("4500.00"),
                    net_after_tax=Decimal("5000.00"),
                )
            )
            db.commit()

            owner1 = db.get(User, self.owner1_id)
            prop1 = db.get(Property, self.prop1_id)
            res = owner_dashboard(property_id=None, ctx=(owner1, prop1), db=db)

        kpis = res["kpis"]
        self.assertEqual(kpis["todays_bookings"], 1)
        self.assertEqual(kpis["todays_earning"], 3200.0)
        self.assertEqual(kpis["todays_check_in"], 1)
        self.assertEqual(kpis["todays_check_out"], 1)
        self.assertGreaterEqual(kpis["current_month_bookings"], 1)
        self.assertGreaterEqual(kpis["current_month_earning"], 3200.0)

        self.assertEqual(res["system_updates"], [])
        self.assertTrue(any(t["id"] == "pending-checkins" for t in res["todays_tasks"]))
        self.assertTrue(any(t["id"] == "pending-checkouts" for t in res["todays_tasks"]))
        self.assertEqual(len(res["todays_bookings_table"]), 1)
        self.assertEqual(res["todays_bookings_table"][0]["booking_id"], "BK-KPI-1")
        self.assertEqual(res["todays_bookings_table"][0]["guest_name"], "Today Guest")
        self.assertEqual(res["todays_bookings_table"][0]["room_assigned"], "Unassigned")


if __name__ == "__main__":
    unittest.main()

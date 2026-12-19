"""Tests for Hotel Owner Booking Engine management, strict property isolation, and Super Admin read-only visibility."""

import os
import sys
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.requests import Request
from starlette.responses import Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DB_USER", "test_user")
os.environ.setdefault("DB_PASSWORD", "test_pass")
os.environ.setdefault("JWT_SECRET_KEY", "test_secret_key_for_booking_engine_mgmt_32")

from app.database import Base
from app.models import AuthSession, Booking, DailyInventory, Property, RatePlan, RoomType, User
from app.routers.booking_engine import PublicBookingCreate, create_public_booking
from app.routers.hotel_admin import (
    _resolve_owner_property,
    owner_booking_engine_bookings,
    owner_cancel_booking_engine_booking,
    owner_confirm_booking_engine_booking,
)
from app.routers.super_admin import (
    SuperAdminBookingStatusRequest,
    enter_hotel_access_mode,
    list_booking_engine_bookings_readonly,
    update_booking_status,
)
from app.security import HOTEL_ACCESS_COOKIE_NAME, SESSION_COOKIE_NAME, create_access_session, hash_password


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    cookie_header = "; ".join(f"{k}={v}" for k, v in (cookies or {}).items())
    headers = [(b"cookie", cookie_header.encode("latin-1"))] if cookie_header else []
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
    }
    return Request(scope)


class TestHotelBookingEngineManagement(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db: Session = SessionLocal()

        self.super_admin = User(
            full_name="Super Admin",
            username="super_admin_be",
            email="sa_be@example.com",
            phone="9999999999",
            phone_number="9999999999",
            password_hash=hash_password("AdminPass123!"),
            role="SUPER_ADMIN",
            account_status="active",
        )
        self.owner_a = User(
            full_name="Owner A",
            username="owner_a_be",
            email="ownera_be@example.com",
            phone="9876543210",
            phone_number="9876543210",
            password_hash=hash_password("OwnerPass123!"),
            role="HOTEL_OWNER",
            account_status="active",
        )
        self.owner_b = User(
            full_name="Owner B",
            username="owner_b_be",
            email="ownerb_be@example.com",
            phone="9876543211",
            phone_number="9876543211",
            password_hash=hash_password("OwnerPass123!"),
            role="HOTEL_OWNER",
            account_status="active",
        )
        self.db.add_all([self.super_admin, self.owner_a, self.owner_b])
        self.db.flush()

        self.prop_a = Property(
            owner_id=self.owner_a.id,
            property_code="PROP-A",
            name="Hotel Alpha",
            slug="hotel-alpha",
            address_line1="1 Alpha St",
            city="Mumbai",
            state="MH",
            postal_code="400001",
            total_rooms=5,
            is_active=True,
            onboarding_status="completed",
        )
        self.prop_b = Property(
            owner_id=self.owner_b.id,
            property_code="PROP-B",
            name="Hotel Beta",
            slug="hotel-beta",
            address_line1="2 Beta St",
            city="Goa",
            state="GA",
            postal_code="403001",
            total_rooms=5,
            is_active=True,
            onboarding_status="completed",
        )
        self.db.add_all([self.prop_a, self.prop_b])
        self.db.flush()

        self.owner_a.property_id = self.prop_a.id
        self.owner_b.property_id = self.prop_b.id

        self.room_a = RoomType(
            property_id=self.prop_a.id,
            code="deluxe-a",
            room_type_code="DELUXE-A",
            name="DELUXE ROOM",
            total_rooms=5,
            total_inventory=5,
            max_guests=4,
            rack_rate=Decimal("3000.00"),
        )
        self.room_b = RoomType(
            property_id=self.prop_b.id,
            code="suite-b",
            room_type_code="SUITE-B",
            name="SUITE ROOM",
            total_rooms=5,
            total_inventory=5,
            max_guests=4,
            rack_rate=Decimal("5000.00"),
        )
        self.db.add_all([self.room_a, self.room_b])
        self.db.flush()

        self.plan_a = RatePlan(
            property_id=self.prop_a.id,
            room_type_id=self.room_a.id,
            code="ep-dbl",
            rate_plan_code="DELUXEA_EP_DBL",
            label="DELUXE ROOM EP, DBL",
            name="DELUXE ROOM EP, DBL",
            meal_plan="EP",
            base_rate=3000,
        )
        self.plan_b = RatePlan(
            property_id=self.prop_b.id,
            room_type_id=self.room_b.id,
            code="cp-dbl",
            rate_plan_code="SUITEB_CP_DBL",
            label="SUITE ROOM CP, DBL",
            name="SUITE ROOM CP, DBL",
            meal_plan="CP",
            base_rate=5000,
        )
        self.db.add_all([self.plan_a, self.plan_b])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _session_ctx(self, user: User) -> tuple[Request, tuple[User, AuthSession]]:
        token, _ = create_access_session(self.db, user, remember_me=False)
        sess = self.db.scalar(
            select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.id.desc())
        )
        assert sess is not None
        return _make_request({SESSION_COOKIE_NAME: token}), (user, sess)

    def test_owner_booking_engine_confirm_cancel_isolation_and_source_filtering(self) -> None:
        ci = date.today() + timedelta(days=2)
        co = ci + timedelta(days=2)

        # Create Booking Engine bookings for Property A and Property B
        be_a1 = create_public_booking(
            PublicBookingCreate(
                property_id=self.prop_a.id,
                room_type_id=self.room_a.id,
                rate_plan_id=self.plan_a.id,
                check_in=ci,
                check_out=co,
                num_rooms=1,
                adults=2,
                children=0,
                customer_name="Guest Alpha 1",
                customer_email="a1@example.com",
                customer_phone="9876543210",
            ),
            db=self.db,
        )
        be_b1 = create_public_booking(
            PublicBookingCreate(
                property_id=self.prop_b.id,
                room_type_id=self.room_b.id,
                rate_plan_id=self.plan_b.id,
                check_in=ci,
                check_out=co,
                num_rooms=1,
                adults=2,
                children=0,
                customer_name="Guest Beta 1",
                customer_email="b1@example.com",
                customer_phone="9876543211",
            ),
            db=self.db,
        )

        # Add an OTA booking to Property A to verify source filtering excludes it
        ota_a = Booking(
            property_id=self.prop_a.id,
            room_type_id=self.room_a.id,
            rate_plan_id=self.plan_a.id,
            booking_id="OTA-999",
            channel="Booking.com",
            business_segment="OTA",
            customer_name="OTA Guest",
            customer_email="ota@example.com",
            customer_phone="9999988888",
            payment_mode="Prepaid",
            state="confirmed",
            checkin_date=ci + timedelta(days=10),
            checkout_date=co + timedelta(days=10),
            num_room_nights=2,
            num_rooms=1,
            pax=2,
            meal_plan="EP",
            total_price=Decimal("6000.00"),
            amount_before_tax=Decimal("6000.00"),
            amount_after_tax=Decimal("6000.00"),
            net_before_tax=Decimal("6000.00"),
            net_after_tax=Decimal("6000.00"),
            to_be_paid_by_customer=Decimal("0.00"),
            payment_status="paid",
        )
        self.db.add(ota_a)
        self.db.commit()

        req_a, ctx_a = self._session_ctx(self.owner_a)
        prop_ctx_a = _resolve_owner_property(request=req_a, property_id=self.prop_a.id, session_ctx=ctx_a, db=self.db)

        # 1 & 11. Owner A sees only Property A's Booking Engine bookings (not OTA, not Property B)
        list_a = owner_booking_engine_bookings(search="", status_filter="all", ctx=prop_ctx_a, db=self.db)
        self.assertFalse(list_a["read_only"])
        self.assertEqual([b["booking_id"] for b in list_a["bookings"]], [be_a1.confirmation_token])
        self.assertEqual(list_a["bookings"][0]["status"], "pending")

        # 2 & 10. Owner A cannot access Property B via manipulated property_id
        with self.assertRaises(HTTPException) as cross_prop_exc:
            _resolve_owner_property(request=req_a, property_id=self.prop_b.id, session_ctx=ctx_a, db=self.db)
        self.assertEqual(cross_prop_exc.exception.status_code, 403)

        # Cannot confirm/cancel Property B's booking either
        with self.assertRaises(HTTPException) as cross_action_exc:
            owner_confirm_booking_engine_booking(be_b1.confirmation_token, ctx=prop_ctx_a, db=self.db)
        self.assertEqual(cross_action_exc.exception.status_code, 403)

        # 3. Owner A confirms Pending booking
        conf_res = owner_confirm_booking_engine_booking(be_a1.confirmation_token, ctx=prop_ctx_a, db=self.db)
        self.assertEqual(conf_res["status"], "confirmed")

        # 5. Duplicate confirm is rejected
        with self.assertRaises(HTTPException) as dup_conf_exc:
            owner_confirm_booking_engine_booking(be_a1.confirmation_token, ctx=prop_ctx_a, db=self.db)
        self.assertEqual(dup_conf_exc.exception.status_code, 422)

        # 4 & 12. Owner A cancels Confirmed booking -> inventory restored once
        inv_before = self.db.scalar(
            select(DailyInventory).where(DailyInventory.room_type_id == self.room_a.id, DailyInventory.stay_date == ci)
        )
        assert inv_before is not None
        self.assertEqual(inv_before.available_rooms, 4)

        cancel_res = owner_cancel_booking_engine_booking(be_a1.confirmation_token, ctx=prop_ctx_a, db=self.db)
        self.assertEqual(cancel_res["status"], "cancelled")
        self.db.refresh(inv_before)
        self.assertEqual(inv_before.available_rooms, 5)

        # 5. Cancelled booking cannot be confirmed or cancelled again
        with self.assertRaises(HTTPException) as re_cancel_exc:
            owner_cancel_booking_engine_booking(be_a1.confirmation_token, ctx=prop_ctx_a, db=self.db)
        self.assertEqual(re_cancel_exc.exception.status_code, 422)

        with self.assertRaises(HTTPException) as re_conf_exc:
            owner_confirm_booking_engine_booking(be_a1.confirmation_token, ctx=prop_ctx_a, db=self.db)
        self.assertEqual(re_conf_exc.exception.status_code, 422)

    def test_super_admin_sees_all_statuses_and_is_strictly_readonly(self) -> None:
        ci = date.today() + timedelta(days=3)
        co = ci + timedelta(days=1)

        b_pending = create_public_booking(
            PublicBookingCreate(
                property_id=self.prop_a.id,
                room_type_id=self.room_a.id,
                rate_plan_id=self.plan_a.id,
                check_in=ci,
                check_out=co,
                num_rooms=1,
                adults=2,
                children=0,
                customer_name="Pending Guest",
                customer_email="p@example.com",
                customer_phone="9876543210",
            ),
            db=self.db,
        )
        b_confirmed = create_public_booking(
            PublicBookingCreate(
                property_id=self.prop_a.id,
                room_type_id=self.room_a.id,
                rate_plan_id=self.plan_a.id,
                check_in=ci,
                check_out=co,
                num_rooms=1,
                adults=2,
                children=0,
                customer_name="Confirmed Guest",
                customer_email="c@example.com",
                customer_phone="9876543210",
            ),
            db=self.db,
        )
        b_cancelled = create_public_booking(
            PublicBookingCreate(
                property_id=self.prop_a.id,
                room_type_id=self.room_a.id,
                rate_plan_id=self.plan_a.id,
                check_in=ci,
                check_out=co,
                num_rooms=1,
                adults=2,
                children=0,
                customer_name="Cancelled Guest",
                customer_email="x@example.com",
                customer_phone="9876543210",
            ),
            db=self.db,
        )

        req_a, ctx_a = self._session_ctx(self.owner_a)
        prop_ctx_a = _resolve_owner_property(request=req_a, property_id=self.prop_a.id, session_ctx=ctx_a, db=self.db)
        owner_confirm_booking_engine_booking(b_confirmed.confirmation_token, ctx=prop_ctx_a, db=self.db)
        owner_cancel_booking_engine_booking(b_cancelled.confirmation_token, ctx=prop_ctx_a, db=self.db)

        # 6, 7, 8. Super Admin sees Pending, Confirmed, and Cancelled
        sa_all = list_booking_engine_bookings_readonly(
            search="",
            property_id=self.prop_a.id,
            status_filter="all",
            page=1,
            page_size=20,
            db=self.db,
        )
        self.assertTrue(sa_all["read_only"])
        statuses = {b["booking_id"]: b["status"] for b in sa_all["bookings"]}
        self.assertEqual(
            statuses,
            {
                b_pending.confirmation_token: "pending",
                b_confirmed.confirmation_token: "confirmed",
                b_cancelled.confirmation_token: "cancelled",
            },
        )

        # 9. Super Admin cannot confirm or cancel via PATCH /super-admin/bookings/{id}/status
        with self.assertRaises(HTTPException) as sa_patch_exc:
            update_booking_status(
                b_pending.confirmation_token,
                SuperAdminBookingStatusRequest(state="cancelled"),
                db=self.db,
            )
        self.assertEqual(sa_patch_exc.exception.status_code, 403)

        # 9. Super Admin in Hotel Access Mode can view read-only, but CANNOT confirm or cancel
        req_sa, ctx_sa = self._session_ctx(self.super_admin)
        ha_resp = Response()
        enter_hotel_access_mode(self.prop_a.id, req_sa, ha_resp, ctx_sa, self.db)
        ha_cookie = ""
        for hdr_name, hdr_val in ha_resp.raw_headers:
            if hdr_name.lower() == b"set-cookie":
                dec = hdr_val.decode("latin-1")
                if dec.startswith(f"{HOTEL_ACCESS_COOKIE_NAME}="):
                    ha_cookie = dec[len(f"{HOTEL_ACCESS_COOKIE_NAME}="):].split(";", 1)[0]
                    break
        req_sa_ha = _make_request({
            SESSION_COOKIE_NAME: req_sa.cookies[SESSION_COOKIE_NAME],
            HOTEL_ACCESS_COOKIE_NAME: ha_cookie,
        })
        sa_hotel_ctx = _resolve_owner_property(request=req_sa_ha, property_id=self.prop_a.id, session_ctx=ctx_sa, db=self.db)

        sa_view = owner_booking_engine_bookings(search="", status_filter="all", ctx=sa_hotel_ctx, db=self.db)
        self.assertTrue(sa_view["read_only"])
        self.assertEqual(len(sa_view["bookings"]), 3)

        with self.assertRaises(HTTPException) as sa_confirm_exc:
            owner_confirm_booking_engine_booking(b_pending.confirmation_token, ctx=sa_hotel_ctx, db=self.db)
        self.assertEqual(sa_confirm_exc.exception.status_code, 403)

        with self.assertRaises(HTTPException) as sa_cancel_exc:
            owner_cancel_booking_engine_booking(b_confirmed.confirmation_token, ctx=sa_hotel_ctx, db=self.db)
        self.assertEqual(sa_cancel_exc.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

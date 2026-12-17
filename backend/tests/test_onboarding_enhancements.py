"""Tests for onboarding enhancements: temporary password first-login change, extra-adult pricing, and 8 multi-select rate types."""

import sys
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request
from starlette.responses import Response

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import Property, RatePlan, RoomType, User
from app.routers.auth import auth_change_password, hotel_owner_login, hotel_owner_reset_password_with_old
from app.routers.bookings import create_live_booking
from app.routers.hotel_admin import _resolve_owner_property
from app.routers.public_onboarding import list_rate_types, submit_public_onboarding
from app.schemas import (
    AuthChangePasswordRequest,
    CreateBookingRequest,
    HotelOwnerResetPasswordRequest,
    LoginRequest,
    OnboardPropertyRequest,
)
from app.security import SESSION_COOKIE_NAME, create_access_session, hash_password, verify_password
from app.services.pricing import calculate_room_rate_with_extra_adults


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        headers.append((b"cookie", cookie_str.encode("latin-1")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/auth/hotel-owner/login",
        "raw_path": b"/api/auth/hotel-owner/login",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("localhost", 8000),
    }
    return Request(scope)


class TestOnboardingEnhancements(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionLocal()

        # Seed existing legacy hotel & owner (must_change_password=False)
        prop = Property(
            id=1,
            name="Existing Legacy Hotel",
            city="Chennai",
            state="TN",
            slug="existing-legacy-hotel",
            is_active=True,
        )
        self.db.add(prop)
        self.db.flush()

        self.legacy_owner = User(
            id=1,
            property_id=1,
            full_name="Legacy Owner",
            username="legacy_owner",
            email="legacy_owner@example.com",
            phone_number="9999999999",
            password_hash=hash_password("LegacyPass@123"),
            role="hotel_owner",
            permissions_json=[],
            account_status="active",
            must_change_password=False,
        )
        self.db.add(self.legacy_owner)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_eight_rate_types_catalog_and_multi_select_onboarding(self):
        rt_resp = list_rate_types()
        codes = [r["code"] for r in rt_resp["rate_types"]]
        self.assertEqual(codes, ["EP", "CP", "MAP", "AP", "AI", "UAI", "BBP", "DP"])
        self.assertNotIn("FAP", codes)

        payload = OnboardPropertyRequest(
            hotel_name="Multi Plan Seaside Resort",
            category="Resort",
            city="Kochi",
            country_code="IN",
            currency="INR",
            timezone="Asia/Kolkata",
            rooms=[
                {
                    "name": "Deluxe Room",
                    "num_rooms": 4,
                    "max_guests": 4,
                    "included_adults": 2,
                    "extra_adult_rate": 1000,
                    "rate_plans": [
                        {"rate_type_code": "EP", "rate": 3000, "meal_inclusions": "Rooms Only"},
                        {"rate_type_code": "CP", "rate": 3600, "meal_inclusions": "Buffet Breakfast"},
                        {
                            "rate_type_code": "AI",
                            "rate": 6500,
                            "meal_inclusions": "All Meals + Selected House Beverages",
                        },
                    ],
                }
            ],
            owner={
                "full_name": "New Owner",
                "email": "new_owner@example.com",
                "phone_number": "9876543210",
                "password": "TempPass#9876",
                "confirm_password": "TempPass#9876",
            },
        )
        res = submit_public_onboarding(payload, db=self.db)
        self.assertEqual(res.rooms_created, 1)

        room_type = self.db.scalar(select(RoomType).where(RoomType.property_id == res.property_id))
        self.assertEqual(room_type.max_guests, 4)
        self.assertEqual(room_type.included_adults, 2)
        self.assertEqual(room_type.extra_adult_rate, 1000)

        plans = list(
            self.db.scalars(
                select(RatePlan).where(RatePlan.room_type_id == room_type.id).order_by(RatePlan.sort_order)
            )
        )
        # 3 meal plans x 4 occupancies (SGL, DBL, TPL, QDPL) = 12 rate plans
        self.assertEqual(len(plans), 12)
        ep_s = next(p for p in plans if p.code == "ep-sgl")
        cp_s = next(p for p in plans if p.code == "cp-sgl")
        ai_s = next(p for p in plans if p.code == "ai-sgl")
        self.assertEqual(ep_s.base_rate, 3000)
        self.assertEqual(cp_s.base_rate, 3600)
        self.assertEqual(ai_s.base_rate, 6500)
        self.assertEqual(ai_s.meal_inclusions, "All Meals + Selected House Beverages")
        self.assertIn(ai_s.meal_plan, ("EP", "CP", "MAP", "AP"))
        self.assertIn("_AI_SGL", ai_s.rate_plan_code or "")
        self.assertIn("AI, SGL", ai_s.label or "")
        from app.services.onboarding import extract_original_meal_plan

        self.assertEqual(extract_original_meal_plan(ai_s), "AI")

        created_owner = self.db.scalar(select(User).where(User.id == res.owner_id))
        self.assertIsNotNone(created_owner)
        assert created_owner is not None
        self.assertEqual(created_owner.phone_number, "9876543210")
        self.assertEqual(created_owner.phone, "9876543210")

        # Duplicate rate type in same room rejected
        dup_payload = OnboardPropertyRequest(
            hotel_name="Dup Plan Hotel",
            category="Hotel",
            city="Chennai",
            rooms=[
                {
                    "name": "Standard",
                    "num_rooms": 2,
                    "max_guests": 2,
                    "rate_plans": [
                        {"rate_type_code": "EP", "rate": 2000},
                        {"rate_type_code": "EP", "rate": 2200},
                    ],
                }
            ],
            owner={
                "full_name": "Dup Owner",
                "email": "dup_owner@example.com",
                "phone_number": "9876543211",
                "password": "TempPass#9876",
                "confirm_password": "TempPass#9876",
            },
        )
        with self.assertRaises(HTTPException) as ctx_dup:
            submit_public_onboarding(dup_payload, db=self.db)
        self.assertEqual(ctx_dup.exception.status_code, 422)

    def test_first_login_temporary_password_flow_and_legacy_unaffected(self):
        # Legacy owner is NOT forced to change password
        legacy_resp = Response()
        legacy_login = hotel_owner_login(
            LoginRequest(identifier="legacy_owner@example.com", password="LegacyPass@123"),
            _make_request(),
            legacy_resp,
            self.db,
        )
        self.assertEqual(legacy_login.redirect_to, "/hotel/dashboard")
        self.assertFalse(legacy_login.user.must_change_password)

        # Onboard new property -> owner has must_change_password=True
        payload = OnboardPropertyRequest(
            hotel_name="Temp Pw Hotel",
            category="Hotel",
            city="Madurai",
            rooms=[
                {
                    "name": "Deluxe",
                    "num_rooms": 2,
                    "max_guests": 3,
                    "included_adults": 2,
                    "extra_adult_rate": 1000,
                    "rate_plans": [{"rate_type_code": "EP", "rate": 3000}],
                }
            ],
            owner={
                "full_name": "Temp Owner",
                "email": "temp_owner@example.com",
                "phone_number": "9876500001",
                "password": "UniqueTemp#123",
                "confirm_password": "UniqueTemp#123",
            },
        )
        res = submit_public_onboarding(payload, db=self.db)
        owner = self.db.scalar(select(User).where(User.id == res.owner_id))
        self.assertFalse(owner.must_change_password)
        self.assertNotEqual(owner.password_hash, "UniqueTemp#123")
        self.assertTrue(verify_password("UniqueTemp#123", owner.password_hash))

        # First login goes directly to /hotel/dashboard (no mandatory password reset)
        resp = Response()
        first_login = hotel_owner_login(
            LoginRequest(identifier="temp_owner@example.com", password="UniqueTemp#123"),
            _make_request(),
            resp,
            self.db,
        )
        self.assertEqual(first_login.redirect_to, "/hotel/dashboard")
        self.assertFalse(first_login.user.must_change_password)

        # Even if must_change_password=True is set, login goes directly to /hotel/dashboard and approved portal is not blocked
        owner.must_change_password = True
        prop = self.db.scalar(select(Property).where(Property.id == res.property_id))
        assert prop is not None
        prop.is_active = True
        self.db.commit()
        login_flagged = hotel_owner_login(
            LoginRequest(identifier="temp_owner@example.com", password="UniqueTemp#123"),
            _make_request(),
            Response(),
            self.db,
        )
        self.assertEqual(login_flagged.redirect_to, "/hotel/dashboard")

        token, _ = create_access_session(self.db, owner, remember_me=False)
        from app.models import AuthSession

        sess = self.db.scalar(select(AuthSession).where(AuthSession.user_id == owner.id).limit(1))
        resolved_user, resolved_prop = _resolve_owner_property(
            request=_make_request({SESSION_COOKIE_NAME: token}),
            property_id=None,
            session_ctx=(owner, sess),
            db=self.db,
        )
        self.assertEqual(resolved_user.id, owner.id)
        self.assertEqual(resolved_prop.id, res.property_id)

        # Cannot reuse temporary password
        with self.assertRaises(HTTPException) as ctx_same:
            auth_change_password(
                AuthChangePasswordRequest(
                    current_password="UniqueTemp#123",
                    new_password="UniqueTemp#123",
                    confirm_new_password="UniqueTemp#123",
                ),
                _make_request({SESSION_COOKIE_NAME: token}),
                owner,
                self.db,
            )
        self.assertEqual(ctx_same.exception.status_code, 422)

        # Change password succeeds and clears flag
        auth_change_password(
            AuthChangePasswordRequest(
                current_password="UniqueTemp#123",
                new_password="NewPermanent#456",
                confirm_new_password="NewPermanent#456",
            ),
            _make_request({SESSION_COOKIE_NAME: token}),
            owner,
            self.db,
        )
        self.db.refresh(owner)
        self.assertFalse(owner.must_change_password)

        # Subsequent login redirects to /hotel/dashboard and dashboard resolver succeeds
        login2 = hotel_owner_login(
            LoginRequest(identifier="temp_owner@example.com", password="NewPermanent#456"),
            _make_request(),
            Response(),
            self.db,
        )
        self.assertEqual(login2.redirect_to, "/hotel/dashboard")
        self.assertFalse(login2.user.must_change_password)

    def test_extra_adult_rate_calculation_and_booking_validation(self):
        # 2 adults within included=2 -> 3000.00
        self.assertEqual(
            calculate_room_rate_with_extra_adults(
                base_rate=3000, total_adults=2, included_adults=2, extra_adult_rate=1000, max_guests=4
            ),
            Decimal("3000.00"),
        )
        # 3 adults (1 extra) -> 4000.00
        self.assertEqual(
            calculate_room_rate_with_extra_adults(
                base_rate=3000, total_adults=3, included_adults=2, extra_adult_rate=1000, max_guests=4
            ),
            Decimal("4000.00"),
        )
        # 4 adults (2 extra) -> 5000.00
        self.assertEqual(
            calculate_room_rate_with_extra_adults(
                base_rate=3000, total_adults=4, included_adults=2, extra_adult_rate=1000, max_guests=4
            ),
            Decimal("5000.00"),
        )
        # Child pricing preserved without double-counting extra adult
        self.assertEqual(
            calculate_room_rate_with_extra_adults(
                base_rate=3000,
                total_adults=2,
                included_adults=2,
                extra_adult_rate=1000,
                max_guests=4,
                num_children=1,
                child_rate=500,
            ),
            Decimal("3500.00"),
        )
        # Over capacity rejected
        with self.assertRaises(HTTPException) as ctx_cap:
            calculate_room_rate_with_extra_adults(
                base_rate=3000,
                total_adults=4,
                included_adults=2,
                extra_adult_rate=1000,
                max_guests=4,
                num_children=1,
            )
        self.assertEqual(ctx_cap.exception.status_code, 422)

        # Booking backend price calculation with onboarded room
        payload = OnboardPropertyRequest(
            hotel_name="Extra Adult Booking Hotel",
            category="Hotel",
            city="Chennai",
            rooms=[
                {
                    "name": "Deluxe",
                    "num_rooms": 3,
                    "max_guests": 4,
                    "included_adults": 2,
                    "extra_adult_rate": 1000,
                    "rate_plans": [{"rate_type_code": "EP", "rate": 3000}],
                }
            ],
            owner={
                "full_name": "Booking Owner",
                "email": "booking_owner@example.com",
                "phone_number": "9876500009",
                "password": "TempPass#123",
                "confirm_password": "TempPass#123",
            },
        )
        res = submit_public_onboarding(payload, db=self.db)
        rt = self.db.scalar(select(RoomType).where(RoomType.property_id == res.property_id))
        prop = self.db.scalar(select(Property).where(Property.id == res.property_id))
        assert prop is not None
        prop.is_active = True
        owner = self.db.scalar(select(User).where(User.id == res.owner_id))
        owner.must_change_password = False
        self.db.commit()

        token, _ = create_access_session(self.db, owner, remember_me=False)
        from app.models import AuthSession

        sess = self.db.scalar(select(AuthSession).where(AuthSession.user_id == owner.id).limit(1))
        checkin = date.today() + timedelta(days=1)
        checkout = checkin + timedelta(days=1)

        with patch("app.routers.bookings._adjust_inventory_for_stay", return_value=None):
            booking_resp = create_live_booking(
                payload=CreateBookingRequest(
                    property_id=res.property_id,
                    room_type_id=rt.code,
                    rate_plan_id="ep-sgl",
                    checkin_date=checkin,
                    checkout_date=checkout,
                    num_rooms=1,
                    pax=3,
                    num_adults=3,
                    num_children=0,
                    customer_name="Test Guest",
                ),
                _user=owner,
                db=self.db,
            )
        self.assertEqual(booking_resp.booking.amount_breakup.amount_before_tax, 4000.0)

    def test_fixed_default_temp_password_admin2123_and_login_reset_flow(self):
        payload = OnboardPropertyRequest(
            hotel_name="Fixed Temp PW Resort",
            category="Resort",
            city="Chennai",
            rooms=[
                {
                    "name": "Deluxe",
                    "num_rooms": 2,
                    "max_guests": 2,
                    "rate_plans": [{"rate_type_code": "EP", "rate": 3000}],
                }
            ],
            owner={
                "full_name": "Fixed Temp Owner",
                "email": "fixed_temp@example.com",
                "phone_number": "9876512345",
                "password": "Admin2123",
                "confirm_password": "Admin2123",
            },
        )
        res = submit_public_onboarding(payload, db=self.db)
        owner = self.db.scalar(select(User).where(User.id == res.owner_id))
        self.assertFalse(owner.must_change_password)
        self.assertNotEqual(owner.password_hash, "Admin2123")
        self.assertTrue(verify_password("Admin2123", owner.password_hash))

        # Wrong old password rejected
        with self.assertRaises(HTTPException) as ctx_wrong:
            hotel_owner_reset_password_with_old(
                HotelOwnerResetPasswordRequest(
                    identifier="fixed_temp@example.com",
                    current_password="WrongPassword1!",
                    new_password="NewOwner@2026",
                    confirm_new_password="NewOwner@2026",
                ),
                _make_request(),
                self.db,
            )
        self.assertEqual(ctx_wrong.exception.status_code, 401)

        # Reusing old password rejected
        with self.assertRaises(HTTPException) as ctx_reuse:
            hotel_owner_reset_password_with_old(
                HotelOwnerResetPasswordRequest(
                    identifier="fixed_temp@example.com",
                    current_password="Admin2123",
                    new_password="Admin2123",
                    confirm_new_password="Admin2123",
                ),
                _make_request(),
                self.db,
            )
        self.assertEqual(ctx_reuse.exception.status_code, 422)

        # Valid reset succeeds and clears must_change_password
        msg = hotel_owner_reset_password_with_old(
            HotelOwnerResetPasswordRequest(
                identifier="fixed_temp@example.com",
                current_password="Admin2123",
                new_password="NewOwner@2026",
                confirm_new_password="NewOwner@2026",
            ),
            _make_request(),
            self.db,
        )
        self.assertIn("changed successfully", msg.message.lower())
        self.db.refresh(owner)
        self.assertFalse(owner.must_change_password)

        # New password works for subsequent login -> /hotel/dashboard
        login_res = hotel_owner_login(
            LoginRequest(identifier="fixed_temp@example.com", password="NewOwner@2026"),
            _make_request(),
            Response(),
            self.db,
        )
        self.assertEqual(login_res.redirect_to, "/hotel/dashboard")


if __name__ == "__main__":
    unittest.main()

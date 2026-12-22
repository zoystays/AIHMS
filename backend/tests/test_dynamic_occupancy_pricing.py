"""Comprehensive tests for Dynamic Occupancy-Based Pricing across Onboarding, Rate Management, and Booking Engine."""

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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DB_USER", "test_user")
os.environ.setdefault("DB_PASSWORD", "test_pass")
os.environ.setdefault("JWT_SECRET_KEY", "test_secret_key_for_dynamic_occupancy_only_32")

from app.database import Base
from app.models import AuthSession, Booking, DailyRate, Property, RatePlan, RoomType, User
from app.routers.booking_engine import (
    PublicBookingCreate,
    create_public_booking,
    get_public_booking,
    search_availability,
)
from app.routers.rates import get_rates_grid
from app.schemas import OnboardPropertyRequest
from app.security import SESSION_COOKIE_NAME, create_access_session
from app.services.onboarding import (
    OCCUPANCY_CODES_BY_GUESTS,
    complete_property_onboarding,
    extract_original_meal_plan,
    extract_rate_plan_occupancy_code,
    extract_rate_plan_occupancy_guests,
)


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


class TestDynamicOccupancyPricing(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db: Session = SessionLocal()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _onboard(
        self,
        hotel_name: str,
        max_guests: int,
        meal_codes: list[str],
        base_rate: int = 3000,
        extra_adult_rate: int = 800,
        email: str = "occ_owner@example.com",
    ):
        payload = OnboardPropertyRequest(
            hotel_name=hotel_name,
            category="Hotel",
            country_code="IN",
            address="10 MG Road",
            city="Bengaluru",
            state="Karnataka",
            currency="INR",
            timezone="Asia/Kolkata",
            mobile="9876543210",
            email="desk@example.com",
            pin_code="560001",
            rooms=[
                {
                    "name": "Deluxe Room",
                    "num_rooms": 4,
                    "max_guests": max_guests,
                    "included_adults": min(2, max_guests),
                    "extra_adult_rate": extra_adult_rate,
                    "rate": base_rate,
                    "rate_plans": [
                        {"rate_type_code": m, "rate": base_rate + i * 500}
                        for i, m in enumerate(meal_codes)
                    ],
                }
            ],
            owner={
                "full_name": "Occupancy Owner",
                "email": email,
                "phone_number": "9876500099",
                "password": "Password123!",
                "confirm_password": "Password123!",
            },
        )
        res = complete_property_onboarding(self.db, payload, creator_user_id=None)
        prop = self.db.scalar(select(Property).where(Property.id == res.property_id))
        assert prop is not None
        prop.is_active = True
        prop.onboarding_status = "completed"
        self.db.commit()
        return res, prop

    def test_onboarding_generates_15_plans_for_max_5_and_3_meals_and_rejects_over_10(self) -> None:
        res, _ = self._onboard("Occupancy Five Resort", max_guests=5, meal_codes=["EP", "CP", "MAP"])
        rt = self.db.scalar(select(RoomType).where(RoomType.property_id == res.property_id))
        assert rt is not None
        plans = list(
            self.db.scalars(
                select(RatePlan).where(RatePlan.room_type_id == rt.id).order_by(RatePlan.sort_order)
            )
        )
        self.assertEqual(len(plans), 15)
        ep_codes = [p.code for p in plans if extract_original_meal_plan(p) == "EP"]
        self.assertEqual(ep_codes, ["ep-sgl", "ep-dbl", "ep-tpl", "ep-qdpl", "ep-5pax"])
        # Initial common rate is copied without adding extra_adult_rate
        for p in plans:
            if extract_original_meal_plan(p) == "EP":
                self.assertEqual(p.base_rate, 3000)

        # Max supported occupancy is 10
        with self.assertRaises(Exception):
            OnboardPropertyRequest(
                hotel_name="Too Many Guests",
                category="Hotel",
                city="Pune",
                rooms=[{"name": "Hall", "num_rooms": 1, "max_guests": 11, "rate": 2000}],
            )

    def test_update_rates_displays_all_variants_independently_with_room_code(self) -> None:
        res, prop = self._onboard(
            "Rates Matrix Hotel",
            max_guests=5,
            meal_codes=["EP", "CP"],
            email="rates_owner@example.com",
        )
        owner = self.db.scalar(select(User).where(User.id == res.owner_id))
        assert owner is not None
        owner.must_change_password = False
        self.db.commit()

        token, _ = create_access_session(self.db, owner, remember_me=False)
        sess = self.db.scalar(select(AuthSession).where(AuthSession.user_id == owner.id))
        assert sess is not None
        req = _make_request({SESSION_COOKIE_NAME: token})

        # Set an independent date-wise rate on ep-tpl only
        rt = self.db.scalar(select(RoomType).where(RoomType.property_id == prop.id))
        assert rt is not None
        tpl_plan = self.db.scalar(
            select(RatePlan).where(RatePlan.room_type_id == rt.id, RatePlan.code == "ep-tpl")
        )
        assert tpl_plan is not None
        stay_d = date(2026, 12, 25)
        self.db.add(DailyRate(rate_plan_id=tpl_plan.id, stay_date=stay_d, rate=4750))
        self.db.commit()

        grid = get_rates_grid(
            request=req,
            start_date=stay_d,
            days=3,
            property_id=prop.id,
            session_ctx=(owner, sess),
            db=self.db,
        )
        self.assertEqual(len(grid.room_types), 1)
        rt_out = grid.room_types[0]
        self.assertEqual(rt_out.id, "deluxe-room")
        self.assertEqual(len(rt_out.rates), 10)
        labels = [r.label for r in rt_out.rates]
        self.assertIn("DELUXE ROOM EP, SGL", labels)
        self.assertIn("DELUXE ROOM EP, 5PAX", labels)
        self.assertEqual(grid.rates[f"ep-tpl|{stay_d.isoformat()}"], 4750)
        self.assertEqual(grid.rates[f"ep-sgl|{stay_d.isoformat()}"], 3000)
        self.assertEqual(grid.rates[f"ep-dbl|{stay_d.isoformat()}"], 3000)

    def test_legacy_s_and_d_compatibility_and_no_fallback(self) -> None:
        prop = Property(
            name="Legacy S/D Resort",
            slug="legacy-sd-resort",
            city="Goa",
            state="GA",
            postal_code="403001",
            total_rooms=5,
            is_active=True,
        )
        self.db.add(prop)
        self.db.flush()
        room = RoomType(
            property_id=prop.id,
            code="classic-room",
            room_type_code="CLASSIC-ROOM",
            name="CLASSIC ROOM",
            total_rooms=3,
            total_inventory=3,
            max_guests=3,
            rack_rate=Decimal("2500.00"),
        )
        self.db.add(room)
        self.db.flush()
        rp_s = RatePlan(
            property_id=prop.id,
            room_type_id=room.id,
            code="ep-s",
            rate_plan_code="CLASSIC_EP_S",
            label="CLASSIC ROOM EP, S",
            name="CLASSIC ROOM EP, S",
            meal_plan="EP",
            base_rate=2500,
        )
        rp_d = RatePlan(
            property_id=prop.id,
            room_type_id=room.id,
            code="ep-d",
            rate_plan_code="CLASSIC_EP_D",
            label="CLASSIC ROOM EP, D",
            name="CLASSIC ROOM EP, D",
            meal_plan="EP",
            base_rate=3200,
        )
        self.db.add_all([rp_s, rp_d])
        self.db.commit()

        self.assertEqual(extract_rate_plan_occupancy_guests(rp_s), 1)
        self.assertEqual(extract_rate_plan_occupancy_code(rp_s), "SGL")
        self.assertEqual(extract_rate_plan_occupancy_guests(rp_d), 2)
        self.assertEqual(extract_rate_plan_occupancy_code(rp_d), "DBL")

        ci = date.today() + timedelta(days=5)
        co = ci + timedelta(days=2)

        # 1 guest -> matches legacy S
        r1 = search_availability(property_id=prop.id, check_in=ci, check_out=co, adults=1, children=0, meal_plan=None, db=self.db)
        self.assertEqual(len(r1[0].rate_plans), 1)
        self.assertEqual(r1[0].rate_plans[0].rate_plan_id, rp_s.id)
        self.assertEqual(r1[0].rate_plans[0].occupancy_code, "SGL")
        self.assertEqual(r1[0].rate_plans[0].total_room_price, Decimal("5000.00"))

        # 2 guests -> matches legacy D
        r2 = search_availability(property_id=prop.id, check_in=ci, check_out=co, adults=2, children=0, meal_plan=None, db=self.db)
        self.assertEqual(r2[0].rate_plans[0].rate_plan_id, rp_d.id)
        self.assertEqual(r2[0].rate_plans[0].occupancy_code, "DBL")
        self.assertEqual(r2[0].rate_plans[0].total_room_price, Decimal("6400.00"))

        # 3 guests when no TPL exists -> NO fallback to D or S
        r3 = search_availability(property_id=prop.id, check_in=ci, check_out=co, adults=3, children=0, meal_plan=None, db=self.db)
        self.assertEqual(r3, [])

        # Booking 3 guests against legacy D must fail with 422
        with self.assertRaises(HTTPException) as bad_exc:
            create_public_booking(
                PublicBookingCreate(
                    property_id=prop.id,
                    room_type_id=room.id,
                    rate_plan_id=rp_d.id,
                    check_in=ci,
                    check_out=co,
                    num_rooms=1,
                    adults=3,
                    children=0,
                    customer_name="Test Guest",
                    customer_email="guest@example.com",
                    customer_phone="9876543210",
                ),
                db=self.db,
            )
        self.assertEqual(bad_exc.exception.status_code, 422)

    def test_all_10_occupancies_all_8_meal_plans_and_end_to_end_booking_flow(self) -> None:
        all_8_meals = ["EP", "CP", "MAP", "AP", "AI", "UAI", "BBP", "DP"]
        _, prop = self._onboard(
            "Grand Ten Occupancy",
            max_guests=10,
            meal_codes=all_8_meals,
            base_rate=2000,
            extra_adult_rate=900,
            email="ten_owner@example.com",
        )
        rt = self.db.scalar(select(RoomType).where(RoomType.property_id == prop.id))
        assert rt is not None
        plans = list(self.db.scalars(select(RatePlan).where(RatePlan.room_type_id == rt.id)))
        self.assertEqual(len(plans), 80)  # 8 meal plans x 10 occupancies

        # Give each EP occupancy a distinct rate
        for guests, occ_code in OCCUPANCY_CODES_BY_GUESTS.items():
            ep_plan = next(p for p in plans if p.code == f"ep-{occ_code.lower()}")
            ep_plan.base_rate = 1000 * guests
        self.db.commit()

        # Verify SGL..10PAX availability and exact pricing
        checkin = date.today() + timedelta(days=5)
        checkout = checkin + timedelta(days=1)
        for guests in range(1, 11):
            occ_code = OCCUPANCY_CODES_BY_GUESTS[guests]
            data = search_availability(
                property_id=prop.id,
                check_in=checkin,
                check_out=checkout,
                adults=guests,
                children=0,
                meal_plan="EP",
                db=self.db,
            )
            self.assertEqual(len(data), 1)
            rp_out = data[0].rate_plans[0]
            self.assertEqual(rp_out.occupancy_code, occ_code)
            self.assertEqual(rp_out.meal_plan, "EP")
            # Extra adult rate is NOT added on top of occupancy rate
            self.assertEqual(rp_out.total_room_price, Decimal(1000 * guests))

        # Verify all 8 meal plans returned for 4 guests (QDPL)
        avail_4 = search_availability(
            property_id=prop.id,
            check_in=checkin,
            check_out=checkout,
            adults=4,
            children=0,
            meal_plan=None,
            db=self.db,
        )
        meals_returned = {p.meal_plan for p in avail_4[0].rate_plans}
        self.assertEqual(meals_returned, set(all_8_meals))

        # Perform end-to-end booking for 7 guests (7PAX) on UAI with date-wise override
        uai_7_plan = next(p for p in plans if p.code == "uai-7pax")
        self.db.add(DailyRate(rate_plan_id=uai_7_plan.id, stay_date=checkin, rate=11500))
        self.db.commit()

        b_data = create_public_booking(
            PublicBookingCreate(
                property_id=prop.id,
                room_type_id=rt.id,
                rate_plan_id=uai_7_plan.id,
                check_in=checkin,
                check_out=checkout,
                num_rooms=1,
                adults=7,
                children=0,
                customer_name="Priya Nair",
                customer_email="priya@example.com",
                customer_phone="+919876543210",
                payment_mode="Prepaid",
            ),
            db=self.db,
        )
        self.assertEqual(b_data.occupancy_code, "7PAX")
        self.assertEqual(b_data.amount_before_tax, Decimal("11500.00"))

        # Verify persisted Booking record & confirmation lookup
        persisted = self.db.scalar(
            select(Booking).where(Booking.booking_id == b_data.confirmation_token)
        )
        assert persisted is not None
        self.assertEqual(persisted.occupancy_code, "7PAX")
        self.assertEqual(persisted.meal_plan, "UAI")
        self.assertEqual(persisted.pax, 7)

        conf_resp = get_public_booking(b_data.confirmation_token, db=self.db)
        self.assertEqual(conf_resp.occupancy_code, "7PAX")

        # Exceeding max_guests (11 > 10) returns empty availability and 422 on booking
        avail_11 = search_availability(
            property_id=prop.id,
            check_in=checkin,
            check_out=checkout,
            adults=11,
            children=0,
            meal_plan=None,
            db=self.db,
        )
        self.assertEqual(avail_11, [])

        with self.assertRaises(HTTPException) as over_exc:
            create_public_booking(
                PublicBookingCreate(
                    property_id=prop.id,
                    room_type_id=rt.id,
                    rate_plan_id=uai_7_plan.id,
                    check_in=checkin,
                    check_out=checkout,
                    num_rooms=1,
                    adults=11,
                    children=0,
                    customer_name="Too Many",
                    customer_email="many@example.com",
                    customer_phone="+919876543210",
                ),
                db=self.db,
            )
        self.assertEqual(over_exc.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()

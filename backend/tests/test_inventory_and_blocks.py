"""Comprehensive tests for Sold, Booking, Blocked, Available inventory calculations, RoomBlock, Update Rooms summary, and Booking Engine sync."""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request
from starlette.responses import Response

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import Booking, Property, RatePlan, RoomType, User
from app.routers.auth import hotel_owner_login
from app.routers.booking_engine import PublicBookingCreate, create_public_booking
from app.routers.hotel_admin import (
    _resolve_owner_property,
    owner_cancel_booking_engine_booking,
    owner_confirm_booking_engine_booking,
)
from app.routers.rates import get_rates_grid
from app.routers.rooms import (
    create_property_room_block,
    get_rooms_inventory,
    release_property_room_block,
    save_rooms_inventory,
)
from app.schemas import LoginRequest, RoomBlockCreateRequest, RoomInventoryUpdateItem, SaveRoomsInventoryRequest
from app.security import HOTEL_OWNER_SESSION_COOKIE_NAME, get_current_session, hash_password
from app.services import booking_engine_service


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items() if v)
        if cookie_str:
            headers.append((b"cookie", cookie_str.encode("latin-1")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/rates",
        "raw_path": b"/api/rates",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 55555),
        "server": ("localhost", 8000),
    }
    return Request(scope)


def _extract_cookies(response: Response) -> dict[str, str]:
    jar: dict[str, str] = {}
    for raw_hdr in response.headers.getlist("set-cookie"):
        name_val = raw_hdr.split(";", 1)[0]
        if "=" in name_val:
            k, v = name_val.split("=", 1)
            jar[k.strip()] = v.strip().strip('"')
    return jar


class TestInventoryAndBlocks(unittest.TestCase):
    def setUp(self):
        booking_engine_service.clear_metadata_cache()
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionLocal()

        self.prop_a = Property(
            id=701,
            name="Inv Test Hotel A",
            city="Goa",
            state="GA",
            slug="inv-test-hotel-a",
            is_active=True,
        )
        self.prop_b = Property(
            id=702,
            name="Inv Test Hotel B",
            city="Kochi",
            state="KL",
            slug="inv-test-hotel-b",
            is_active=True,
        )
        self.db.add_all([self.prop_a, self.prop_b])
        self.db.flush()

        pw = hash_password("TestPass@123")
        self.owner_a = User(
            username="owner_inv_a",
            full_name="Owner Inv A",
            email="owner_inv_a@example.com",
            phone_number="+919900002001",
            password_hash=pw,
            role="HOTEL_OWNER",
            property_id=self.prop_a.id,
            account_status="active",
        )
        self.owner_b = User(
            username="owner_inv_b",
            full_name="Owner Inv B",
            email="owner_inv_b@example.com",
            phone_number="+919900002002",
            password_hash=pw,
            role="HOTEL_OWNER",
            property_id=self.prop_b.id,
            account_status="active",
        )
        self.db.add_all([self.owner_a, self.owner_b])
        self.db.flush()
        self.prop_a.owner_id = self.owner_a.id
        self.prop_b.owner_id = self.owner_b.id

        self.rt_std = RoomType(
            property_id=self.prop_a.id,
            name="Standard Room",
            code="standard-room",
            total_rooms=10,
            total_inventory=10,
            max_guests=2,
            rack_rate=2000,
        )
        self.rt_dlx = RoomType(
            property_id=self.prop_a.id,
            name="Deluxe Room",
            code="deluxe-room",
            total_rooms=5,
            total_inventory=5,
            max_guests=2,
            rack_rate=3500,
        )
        self.rt_b = RoomType(
            property_id=self.prop_b.id,
            name="Suite B",
            code="suite-b",
            total_rooms=4,
            total_inventory=4,
            max_guests=2,
            rack_rate=5000,
        )
        self.db.add_all([self.rt_std, self.rt_dlx, self.rt_b])
        self.db.flush()

        self.rp_std = RatePlan(
            room_type_id=self.rt_std.id,
            name="Standard EP DBL",
            code="ep-dbl",
            meal_plan="EP",
            base_rate=2000,
        )
        self.rp_dlx = RatePlan(
            room_type_id=self.rt_dlx.id,
            name="Deluxe EP DBL",
            code="ep-dbl",
            meal_plan="EP",
            base_rate=3500,
        )
        self.db.add_all([self.rp_std, self.rp_dlx])
        self.db.commit()

    def tearDown(self):
        booking_engine_service.clear_metadata_cache()
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def _login_owner(self, username: str) -> tuple[Request, tuple]:
        resp = Response()
        hotel_owner_login(
            LoginRequest(identifier=username, password="TestPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        cookies = _extract_cookies(resp)
        req = _make_request({HOTEL_OWNER_SESSION_COOKIE_NAME: cookies[HOTEL_OWNER_SESSION_COOKIE_NAME]})
        return req, get_current_session(req, self.db)

    def test_total_sold_blocked_available_and_block_release(self):
        req_a, sess_a = self._login_owner("owner_inv_a")
        d1 = date.today() + timedelta(days=5)
        d2 = d1 + timedelta(days=2)

        # Create two Booking Engine reservations totaling 4 rooms (1 + 3) on d1..d2-1
        create_public_booking(
            PublicBookingCreate(
                property_id=self.prop_a.id,
                room_type_id=self.rt_std.id,
                rate_plan_id=self.rp_std.id,
                check_in=d1,
                check_out=d2,
                num_rooms=1,
                adults=2,
                children=0,
                customer_name="Guest One",
                customer_email="g1@example.com",
                customer_phone="+919876543210",
            ),
            self.db,
        )
        be2 = create_public_booking(
            PublicBookingCreate(
                property_id=self.prop_a.id,
                room_type_id=self.rt_std.id,
                rate_plan_id=self.rp_std.id,
                check_in=d1,
                check_out=d2,
                num_rooms=3,
                adults=6,
                children=0,
                customer_name="Guest Two",
                customer_email="g2@example.com",
                customer_phone="+919876543211",
            ),
            self.db,
        )

        # Block 2 rooms on d1..d2-1
        blk = create_property_room_block(
            RoomBlockCreateRequest(
                property_id=self.prop_a.id,
                room_type_id="standard-room",
                quantity=2,
                start_date=d1,
                end_date=d2 - timedelta(days=1),
                reason="Maintenance",
                notes="AC service",
            ),
            req_a,
            sess_a,
            self.db,
        )

        # Verify: Total 10, Sold 4, Booking 4 (not double-counted), Blocked 2 -> Available 4!
        grid = get_rates_grid(req_a, start_date=d1, days=3, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        std_out = next(r for r in grid.room_types if r.id == "standard-room")
        day_d1 = std_out.availability[0]
        self.assertEqual(day_d1.sold_rooms, 4)
        self.assertEqual(day_d1.booking_rooms, 4)
        self.assertEqual(day_d1.booking_count, 2)
        self.assertEqual(day_d1.blocked_rooms, 2)
        self.assertEqual(day_d1.available_rooms, 4)
        # Checkout date d2 is NOT consumed
        day_checkout = std_out.availability[2]
        self.assertEqual(day_checkout.sold_rooms, 0)
        self.assertEqual(day_checkout.blocked_rooms, 0)
        self.assertEqual(day_checkout.available_rooms, 10)

        # Over-blocking (5 > 4 available) must be rejected with 409
        with self.assertRaises(HTTPException) as blk_err:
            create_property_room_block(
                RoomBlockCreateRequest(
                    property_id=self.prop_a.id,
                    room_type_id="standard-room",
                    quantity=5,
                    start_date=d1,
                    end_date=d1,
                    reason="Renovation",
                ),
                req_a,
                sess_a,
                self.db,
            )
        self.assertEqual(blk_err.exception.status_code, 409)

        # Overbooking via Booking Engine (5 > 4 available) must be rejected with 409
        with self.assertRaises(HTTPException) as ob_err:
            create_public_booking(
                PublicBookingCreate(
                    property_id=self.prop_a.id,
                    room_type_id=self.rt_std.id,
                    rate_plan_id=self.rp_std.id,
                    check_in=d1,
                    check_out=d2,
                    num_rooms=5,
                    adults=10,
                    children=0,
                    customer_name="Overbooker",
                    customer_email="ob@example.com",
                    customer_phone="+919876543212",
                ),
                self.db,
            )
        self.assertEqual(ob_err.exception.status_code, 409)

        # Update Rooms cannot overwrite available_rooms above Total - Sold - Blocked (4)
        with self.assertRaises(HTTPException) as ur_err:
            save_rooms_inventory(
                SaveRoomsInventoryRequest(
                    property_id=self.prop_a.id,
                    updates=[
                        RoomInventoryUpdateItem(
                            room_type_id="standard-room",
                            stay_date=d1,
                            available_rooms=9,
                        )
                    ],
                ),
                req_a,
                sess_a,
                self.db,
            )
        self.assertEqual(ur_err.exception.status_code, 422)

        # Update Rooms summary: Total rooms = 10+5=15, Occupied=4, Blocked=2, Sellable=13, Occ% = round(4/13*100)=31%
        inv_res = get_rooms_inventory(
            req_a, start_date=d1, days=7, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db
        )
        summary_d1 = inv_res.daily_summary[d1.isoformat()]
        self.assertEqual(summary_d1["total_available_rooms"], 9)  # 4 std + 5 dlx
        self.assertEqual(summary_d1["occupied_rooms"], 4)
        self.assertEqual(summary_d1["blocked_rooms"], 2)
        self.assertEqual(summary_d1["sellable_rooms"], 13)
        self.assertEqual(summary_d1["occupancy_pct"], 31)

        # Confirm & Cancel second booking (3 rooms) -> Sold becomes 1, Available becomes 7
        owner_ctx = _resolve_owner_property(req_a, self.prop_a.id, sess_a, self.db)
        owner_confirm_booking_engine_booking(be2.confirmation_token, ctx=owner_ctx, db=self.db)
        owner_cancel_booking_engine_booking(be2.confirmation_token, ctx=owner_ctx, db=self.db)
        grid2 = get_rates_grid(req_a, start_date=d1, days=3, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        std_after_cancel = next(r for r in grid2.room_types if r.id == "standard-room").availability[0]
        self.assertEqual(std_after_cancel.sold_rooms, 1)
        self.assertEqual(std_after_cancel.booking_rooms, 1)
        self.assertEqual(std_after_cancel.available_rooms, 7)

        # Release block (2 rooms) -> Blocked becomes 0, Available becomes 9
        release_property_room_block(blk.id, req_a, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        grid3 = get_rates_grid(req_a, start_date=d1, days=3, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        std_after_release = next(r for r in grid3.room_types if r.id == "standard-room").availability[0]
        self.assertEqual(std_after_release.blocked_rooms, 0)
        self.assertEqual(std_after_release.available_rooms, 9)

    def test_zero_sellable_rooms_and_pending_and_checked_out_policies(self):
        req_a, sess_a = self._login_owner("owner_inv_a")
        d1 = date.today() + timedelta(days=10)

        # Pending booking WITHOUT inventory_deducted=True must NOT consume Sold
        self.db.add(
            Booking(
                property_id=self.prop_a.id,
                room_type_id=self.rt_dlx.id,
                rate_plan_id=self.rp_dlx.id,
                booking_id="PEND-NOHOLD-1",
                channel="Booking Engine",
                customer_name="Pending Guest",
                customer_email="pend@example.com",
                customer_phone="+919000000001",
                state="tentative",
                checkin_date=d1,
                checkout_date=d1 + timedelta(days=1),
                num_room_nights=2,
                num_rooms=2,
                total_price=0,
                amount_before_tax=0,
                tax=0,
                amount_after_tax=0,
                net_before_tax=0,
                net_after_tax=0,
                to_be_paid_by_customer=0,
                inventory_deducted=False,
                inventory_restored=False,
            )
        )
        # Checked-out booking must NOT consume future dates
        self.db.add(
            Booking(
                property_id=self.prop_a.id,
                room_type_id=self.rt_dlx.id,
                rate_plan_id=self.rp_dlx.id,
                booking_id="CHKOUT-1",
                channel="Direct",
                customer_name="CheckedOut Guest",
                customer_email="co@example.com",
                customer_phone="+919000000002",
                state="checked_out",
                checkin_date=d1,
                checkout_date=d1 + timedelta(days=2),
                num_room_nights=2,
                num_rooms=1,
                total_price=0,
                amount_before_tax=0,
                tax=0,
                amount_after_tax=0,
                net_before_tax=0,
                net_after_tax=0,
                to_be_paid_by_customer=0,
                inventory_deducted=True,
                inventory_restored=False,
            )
        )
        self.db.commit()

        # Block all 5 Deluxe rooms -> sellable = 0 -> occupancy_pct = 0 (no division error)
        create_property_room_block(
            RoomBlockCreateRequest(
                property_id=self.prop_a.id,
                room_type_id="deluxe-room",
                quantity=5,
                start_date=d1,
                end_date=d1,
                reason="Temporary Closure",
            ),
            req_a,
            sess_a,
            self.db,
        )

        grid = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        dlx_day = next(r for r in grid.room_types if r.id == "deluxe-room").availability[0]
        self.assertEqual(dlx_day.sold_rooms, 0)
        self.assertEqual(dlx_day.blocked_rooms, 5)
        self.assertEqual(dlx_day.available_rooms, 0)
        self.assertEqual(dlx_day.occupancy_pct, 0)

    def test_cross_property_block_release_forbidden(self):
        req_a, sess_a = self._login_owner("owner_inv_a")
        req_b, sess_b = self._login_owner("owner_inv_b")
        d1 = date.today() + timedelta(days=12)

        blk_a = create_property_room_block(
            RoomBlockCreateRequest(
                property_id=self.prop_a.id,
                room_type_id="standard-room",
                quantity=1,
                start_date=d1,
                end_date=d1,
                reason="Owner Use",
            ),
            req_a,
            sess_a,
            self.db,
        )
        with self.assertRaises(HTTPException) as cross_err:
            release_property_room_block(blk_a.id, req_b, property_id=self.prop_b.id, session_ctx=sess_b, db=self.db)
        self.assertEqual(cross_err.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()

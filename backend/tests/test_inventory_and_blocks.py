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
            property_id=self.prop_a.id,
            room_type_id=self.rt_std.id,
            name="Standard EP DBL",
            label="Standard EP, DBL",
            code="ep-dbl",
            meal_plan="EP",
            base_rate=2000,
        )
        self.rp_dlx = RatePlan(
            property_id=self.prop_a.id,
            room_type_id=self.rt_dlx.id,
            name="Deluxe EP DBL",
            label="Deluxe EP, DBL",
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

        # Update Rooms cannot overwrite available_rooms above Total - Sold (6)
        with self.assertRaises(HTTPException) as ur_err:
            save_rooms_inventory(
                SaveRoomsInventoryRequest(
                    property_id=self.prop_a.id,
                    updates=[
                        RoomInventoryUpdateItem(
                            room_type_id="standard-room",
                            stay_date=d1,
                            available_rooms=10,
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

    def test_manual_inventory_reduction_and_increase_syncs_room_blocks_with_bookings(self):
        req_a, sess_a = self._login_owner("owner_inv_a")
        d1 = date.today() + timedelta(days=15)
        d2 = d1 + timedelta(days=1)

        # 5 physical rooms (rt_dlx): reduce 5 -> 3 => Available=3, Blocked=2, Sold=0
        save_rooms_inventory(
            SaveRoomsInventoryRequest(
                property_id=self.prop_a.id,
                updates=[RoomInventoryUpdateItem(room_type_id="deluxe-room", stay_date=d1, available_rooms=3)],
            ),
            req_a,
            sess_a,
            self.db,
        )
        grid1 = get_rates_grid(req_a, start_date=d1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        dlx_d1 = next(r for r in grid1.room_types if r.id == "deluxe-room").availability[0]
        dlx_d2 = next(r for r in grid1.room_types if r.id == "deluxe-room").availability[1]
        self.assertEqual((dlx_d1.available_rooms, dlx_d1.blocked_rooms, dlx_d1.sold_rooms), (3, 2, 0))
        self.assertEqual((dlx_d2.available_rooms, dlx_d2.blocked_rooms, dlx_d2.sold_rooms), (5, 0, 0))

        # Increase 3 -> 5 releases the 2 manual blocks
        save_rooms_inventory(
            SaveRoomsInventoryRequest(
                property_id=self.prop_a.id,
                updates=[RoomInventoryUpdateItem(room_type_id="deluxe-room", stay_date=d1, available_rooms=5)],
            ),
            req_a,
            sess_a,
            self.db,
        )
        grid2 = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        dlx_after_inc = next(r for r in grid2.room_types if r.id == "deluxe-room").availability[0]
        self.assertEqual((dlx_after_inc.available_rooms, dlx_after_inc.blocked_rooms, dlx_after_inc.sold_rooms), (5, 0, 0))

        # Add 2 confirmed bookings => Sold=2, Blocked=0, Available=3
        self.db.add(
            Booking(
                property_id=self.prop_a.id,
                room_type_id=self.rt_dlx.id,
                rate_plan_id=self.rp_dlx.id,
                booking_id="CONF-DLX-2",
                channel="Booking Engine",
                customer_name="Confirmed Guest",
                customer_email="conf@example.com",
                customer_phone="+919000000099",
                state="confirmed",
                checkin_date=d1,
                checkout_date=d2,
                num_room_nights=2,
                num_rooms=2,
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

        # Reduce 3 -> 2 => Sold=2, Blocked=1, Available=2
        save_rooms_inventory(
            SaveRoomsInventoryRequest(
                property_id=self.prop_a.id,
                updates=[RoomInventoryUpdateItem(room_type_id="deluxe-room", stay_date=d1, available_rooms=2)],
            ),
            req_a,
            sess_a,
            self.db,
        )
        grid3 = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        dlx_with_blk = next(r for r in grid3.room_types if r.id == "deluxe-room").availability[0]
        self.assertEqual((dlx_with_blk.available_rooms, dlx_with_blk.blocked_rooms, dlx_with_blk.sold_rooms), (2, 1, 2))

        # Increase 2 -> 3 releases the 1 manual block => Sold=2, Blocked=0, Available=3
        save_rooms_inventory(
            SaveRoomsInventoryRequest(
                property_id=self.prop_a.id,
                updates=[RoomInventoryUpdateItem(room_type_id="deluxe-room", stay_date=d1, available_rooms=3)],
            ),
            req_a,
            sess_a,
            self.db,
        )
        grid4 = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
        dlx_restored = next(r for r in grid4.room_types if r.id == "deluxe-room").availability[0]
        self.assertEqual((dlx_restored.available_rooms, dlx_restored.blocked_rooms, dlx_restored.sold_rooms), (3, 0, 2))

    def test_noshow_modify_bulk_legacy_null_and_missing_room_blocks_table(self):
        from unittest.mock import patch
        from app.routers.bookings import cancel_live_booking, create_live_booking, mark_booking_no_show
        from app.routers.bulk import bulk_update_inventory
        from app.schemas import BulkInventoryItemIn, BulkInventoryRequest, CreateBookingRequest

        req_a, sess_a = self._login_owner("owner_inv_a")
        d1 = date.today() + timedelta(days=20)
        d2 = d1 + timedelta(days=1)

        with (
            patch("app.routers.bulk.push_inventory_update", return_value={"skipped": True}),
            patch("app.routers.bulk.sync_property_inventory_to_php", return_value={"skipped": True}),
            patch("app.services.php_inventory_sync.sync_property_inventory_to_php", return_value={"skipped": True}),
        ):
            # 1. Bulk inventory reduction 5 -> 3 creates 2 manual blocks; increase 3 -> 5 releases them
            bulk_update_inventory(
                BulkInventoryRequest(from_date=d1, to_date=d1, items=[BulkInventoryItemIn(room_type_id="deluxe-room", count=3)]),
                req_a,
                property_id=self.prop_a.id,
                session_ctx=sess_a,
                db=self.db,
            )
            g1 = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            dlx1 = next(r for r in g1.room_types if r.id == "deluxe-room").availability[0]
            self.assertEqual((dlx1.sold_rooms, dlx1.blocked_rooms, dlx1.available_rooms), (0, 2, 3))

            # 2. Booking creation respects existing 2 blocked rooms -> 2 rooms OK, 4 rooms rejected (422)
            with self.assertRaises(HTTPException) as over_blk:
                create_live_booking(
                    CreateBookingRequest(
                        property_id=self.prop_a.id,
                        room_type_id="deluxe-room",
                        rate_plan_id="ep-dbl",
                        checkin_date=d1,
                        checkout_date=d2,
                        num_rooms=4,
                        pax=2,
                        num_adults=2,
                        num_children=0,
                        customer_name="Too Many",
                    ),
                    _user=self.owner_a,
                    db=self.db,
                )
            self.assertEqual(over_blk.exception.status_code, 422)

            b_res = create_live_booking(
                CreateBookingRequest(
                    property_id=self.prop_a.id,
                    room_type_id="deluxe-room",
                    rate_plan_id="ep-dbl",
                    checkin_date=d1,
                    checkout_date=d2,
                    num_rooms=2,
                    pax=2,
                    num_adults=2,
                    num_children=0,
                    customer_name="Valid Guest",
                ),
                _user=self.owner_a,
                db=self.db,
            )
            g2 = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            dlx2 = next(r for r in g2.room_types if r.id == "deluxe-room").availability[0]
            self.assertEqual((dlx2.sold_rooms, dlx2.blocked_rooms, dlx2.available_rooms), (2, 2, 1))

            # 3. Cancel booking -> restores to 3 (not 5, because 2 remain blocked!)
            cancel_live_booking(b_res.booking.booking_id, property_id=self.prop_a.id, _user=self.owner_a, db=self.db)
            g3 = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            dlx3 = next(r for r in g3.room_types if r.id == "deluxe-room").availability[0]
            self.assertEqual((dlx3.sold_rooms, dlx3.blocked_rooms, dlx3.available_rooms), (0, 2, 3))

            # 4. Bulk increase 3 -> 5 releases manual blocks
            bulk_update_inventory(
                BulkInventoryRequest(from_date=d1, to_date=d1, items=[BulkInventoryItemIn(room_type_id="deluxe-room", count=5)]),
                req_a,
                property_id=self.prop_a.id,
                session_ctx=sess_a,
                db=self.db,
            )

            # 5. No-show ("noshow") does NOT count as Sold; "modify" DOES count as Sold
            d_ns = d1 + timedelta(days=5)
            self.db.add_all(
                [
                    Booking(
                        property_id=self.prop_a.id,
                        room_type_id=self.rt_dlx.id,
                        rate_plan_id=self.rp_dlx.id,
                        booking_id="NS-1",
                        channel="Direct",
                        customer_name="NoShow Guest",
                        customer_email="ns@example.com",
                        customer_phone="111",
                        state="noshow",
                        checkin_date=d_ns,
                        checkout_date=d_ns + timedelta(days=1),
                        num_room_nights=1,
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
                    ),
                    Booking(
                        property_id=self.prop_a.id,
                        room_type_id=self.rt_dlx.id,
                        rate_plan_id=self.rp_dlx.id,
                        booking_id="MOD-1",
                        channel="Aiosell",
                        customer_name="Modified Guest",
                        customer_email="mod@example.com",
                        customer_phone="222",
                        state="modify",
                        checkin_date=d_ns,
                        checkout_date=d_ns + timedelta(days=1),
                        num_room_nights=2,
                        num_rooms=2,
                        total_price=0,
                        amount_before_tax=0,
                        tax=0,
                        amount_after_tax=0,
                        net_before_tax=0,
                        net_after_tax=0,
                        to_be_paid_by_customer=0,
                        inventory_deducted=True,
                        inventory_restored=False,
                    ),
                ]
            )
            self.db.commit()

            g4 = get_rates_grid(req_a, start_date=d_ns, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            dlx4 = next(r for r in g4.room_types if r.id == "deluxe-room").availability[0]
            # 2 (modify) = 2 Sold; noshow skipped; Available = 3
            self.assertEqual((dlx4.sold_rooms, dlx4.blocked_rooms, dlx4.available_rooms), (2, 0, 3))

            # Legacy NULL room_type_id resolver: deterministic via rate_plan, skipped if ambiguous
            from app.services.inventory_service import _resolve_booking_room_type_id

            legacy_with_rp = Booking(
                property_id=self.prop_a.id,
                room_type_id=None,
                rate_plan=self.rp_dlx,
            )
            legacy_ambiguous = Booking(
                property_id=self.prop_a.id,
                room_type_id=None,
                rate_plan=None,
            )
            self.assertEqual(_resolve_booking_room_type_id(legacy_with_rp), self.rt_dlx.id)
            self.assertIsNone(_resolve_booking_room_type_id(legacy_ambiguous))

            # 6. Missing room_blocks table compatibility: safely returns blocked=0 without errors
            with patch("app.services.inventory_service.has_room_blocks_table", return_value=False):
                g5 = get_rates_grid(req_a, start_date=d_ns, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
                dlx5 = next(r for r in g5.room_types if r.id == "deluxe-room").availability[0]
                self.assertEqual((dlx5.sold_rooms, dlx5.blocked_rooms, dlx5.available_rooms), (2, 0, 3))

    def test_tentative_expiry_and_webhook_cancel_modify_idempotency(self) -> None:
        from datetime import datetime
        from unittest.mock import patch

        from app.routers.bookings import expire_tentative_bookings
        from app.routers.webhooks import (
            AiosellBookingWebhookPayload,
            WebhookOccupancy,
            WebhookRoom,
            receive_aiosell_booking_webhook,
        )
        from app.schemas import CreateBookingRequest
        from app.routers.bookings import create_live_booking

        req_a, sess_a = self._login_owner("owner_inv_a")
        d1 = date.today() + timedelta(days=30)
        d2 = d1 + timedelta(days=1)
        d3 = d2 + timedelta(days=1)

        with (
            patch("app.services.aiosell.push_inventory_update", return_value={"skipped": True}),
            patch("app.services.php_inventory_sync.sync_property_inventory_to_php", return_value={"skipped": True}),
            patch("app.routers.webhooks._verify_webhook_basic_auth", return_value=None),
        ):
            # 1. Tentative booking expiry with an existing block restores full eligible availability
            create_property_room_block(
                RoomBlockCreateRequest(
                    property_id=self.prop_a.id,
                    room_type_id="deluxe-room",
                    quantity=1,
                    start_date=d1,
                    end_date=d1,
                    reason="Maintenance",
                ),
                req_a,
                session_ctx=sess_a,
                db=self.db,
            )
            tent_res = create_live_booking(
                CreateBookingRequest(
                    property_id=self.prop_a.id,
                    room_type_id="deluxe-room",
                    rate_plan_id="ep-dbl",
                    checkin_date=d1,
                    checkout_date=d2,
                    num_rooms=2,
                    pax=2,
                    num_adults=2,
                    num_children=0,
                    customer_name="Tentative Guest",
                    is_tentative=True,
                    expiration_mins=15,
                ),
                _user=self.owner_a,
                db=self.db,
            )
            g_before = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            dlx_before = next(r for r in g_before.room_types if r.id == "deluxe-room").availability[0]
            self.assertEqual((dlx_before.sold_rooms, dlx_before.blocked_rooms, dlx_before.available_rooms), (2, 1, 2))

            tent_row = self.db.query(Booking).filter(Booking.booking_id == tent_res.booking.booking_id).one()
            tent_row.tentative_expires_at = datetime.now() - timedelta(minutes=5)
            self.db.commit()

            expired_count = expire_tentative_bookings(self.db)
            self.assertEqual(expired_count, 1)
            self.db.refresh(tent_row)
            self.assertEqual(tent_row.state, "expired")
            self.assertTrue(tent_row.inventory_restored)

            g_after = get_rates_grid(req_a, start_date=d1, days=1, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            dlx_after = next(r for r in g_after.room_types if r.id == "deluxe-room").availability[0]
            self.assertEqual((dlx_after.sold_rooms, dlx_after.blocked_rooms, dlx_after.available_rooms), (0, 1, 4))

            # 2. Webhook book on d2..d3 (2 rooms)
            d_w1 = d3 + timedelta(days=2)
            d_w2 = d_w1 + timedelta(days=1)
            d_w3 = d_w2 + timedelta(days=1)
            self.prop_a.external_hotel_id = "TEST-HC-701"
            self.db.commit()

            book_payload = AiosellBookingWebhookPayload(
                action="book",
                hotelCode="TEST-HC-701",
                bookingId="WH-INV-1",
                checkin=d_w1,
                checkout=d_w2,
                rooms=[
                    WebhookRoom(roomCode="deluxe-room", rateplanCode="ep-dbl", occupancy=WebhookOccupancy(adults=2)),
                    WebhookRoom(roomCode="deluxe-room", rateplanCode="ep-dbl", occupancy=WebhookOccupancy(adults=2)),
                ],
            )
            receive_aiosell_booking_webhook(book_payload, req_a, db=self.db)
            gw1 = get_rates_grid(req_a, start_date=d_w1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            av1 = next(r for r in gw1.room_types if r.id == "deluxe-room").availability
            self.assertEqual((av1[0].sold_rooms, av1[0].available_rooms), (2, 3))
            self.assertEqual((av1[1].sold_rooms, av1[1].available_rooms), (0, 5))

            # 3. Webhook modify moves booking from d_w1 to d_w2 (1 room)
            mod_payload = AiosellBookingWebhookPayload(
                action="modify",
                hotelCode="TEST-HC-701",
                bookingId="WH-INV-1",
                checkin=d_w2,
                checkout=d_w3,
                rooms=[
                    WebhookRoom(roomCode="deluxe-room", rateplanCode="ep-dbl", occupancy=WebhookOccupancy(adults=2)),
                ],
            )
            receive_aiosell_booking_webhook(mod_payload, req_a, db=self.db)
            gw2 = get_rates_grid(req_a, start_date=d_w1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            av2 = next(r for r in gw2.room_types if r.id == "deluxe-room").availability
            self.assertEqual((av2[0].sold_rooms, av2[0].available_rooms), (0, 5))
            self.assertEqual((av2[1].sold_rooms, av2[1].available_rooms), (1, 4))

            # 4. Duplicate modify webhook does not double-restore or double-deduct
            receive_aiosell_booking_webhook(mod_payload, req_a, db=self.db)
            gw3 = get_rates_grid(req_a, start_date=d_w1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            av3 = next(r for r in gw3.room_types if r.id == "deluxe-room").availability
            self.assertEqual((av3[0].sold_rooms, av3[0].available_rooms), (0, 5))
            self.assertEqual((av3[1].sold_rooms, av3[1].available_rooms), (1, 4))

            # 5. Modify on same date (1 -> 2 rooms) excludes old booking from Sold during restore & deduct
            mod_same_date = AiosellBookingWebhookPayload(
                action="modify",
                hotelCode="TEST-HC-701",
                bookingId="WH-INV-1",
                checkin=d_w2,
                checkout=d_w3,
                rooms=[
                    WebhookRoom(roomCode="deluxe-room", rateplanCode="ep-dbl", occupancy=WebhookOccupancy(adults=2)),
                    WebhookRoom(roomCode="deluxe-room", rateplanCode="ep-dbl", occupancy=WebhookOccupancy(adults=2)),
                ],
            )
            receive_aiosell_booking_webhook(mod_same_date, req_a, db=self.db)
            gw4 = get_rates_grid(req_a, start_date=d_w1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            av4 = next(r for r in gw4.room_types if r.id == "deluxe-room").availability
            self.assertEqual((av4[1].sold_rooms, av4[1].available_rooms), (2, 3))

            # 6. Webhook cancel restores d_w2 to full 5; duplicate cancel does not double-restore
            cancel_payload = AiosellBookingWebhookPayload(
                action="cancel",
                hotelCode="TEST-HC-701",
                bookingId="WH-INV-1",
                checkin=d_w2,
                checkout=d_w3,
            )
            receive_aiosell_booking_webhook(cancel_payload, req_a, db=self.db)
            receive_aiosell_booking_webhook(cancel_payload, req_a, db=self.db)
            gw5 = get_rates_grid(req_a, start_date=d_w1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            av5 = next(r for r in gw5.room_types if r.id == "deluxe-room").availability
            self.assertEqual((av5[1].sold_rooms, av5[1].available_rooms), (0, 5))

    def test_unblock_quantity_scenarios_and_cross_property_isolation(self) -> None:
        from unittest.mock import patch

        from app.routers.bookings import create_live_booking
        from app.routers.rooms import unblock_property_rooms
        from app.schemas import CreateBookingRequest, RoomBlockUnblockRequest

        req_a, sess_a = self._login_owner("owner_inv_a")
        req_b, sess_b = self._login_owner("owner_inv_b")
        d1 = date.today() + timedelta(days=40)
        d2 = d1 + timedelta(days=1)

        with (
            patch("app.services.aiosell.push_inventory_update", return_value={"skipped": True}),
            patch("app.services.php_inventory_sync.sync_property_inventory_to_php", return_value={"skipped": True}) as php_mock,
        ):
            # Scenario G: Two blocks across d1..d2 totaling 3 blocked rooms (2 + 1)
            create_property_room_block(
                RoomBlockCreateRequest(
                    property_id=self.prop_a.id,
                    room_type_id="deluxe-room",
                    quantity=2,
                    start_date=d1,
                    end_date=d2,
                    reason="Maintenance",
                ),
                req_a,
                session_ctx=sess_a,
                db=self.db,
            )
            create_property_room_block(
                RoomBlockCreateRequest(
                    property_id=self.prop_a.id,
                    room_type_id="deluxe-room",
                    quantity=1,
                    start_date=d1,
                    end_date=d1,
                    reason="Owner Use",
                ),
                req_a,
                session_ctx=sess_a,
                db=self.db,
            )
            g_blk = get_rates_grid(req_a, start_date=d1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            av_blk = next(r for r in g_blk.room_types if r.id == "deluxe-room").availability
            self.assertEqual((av_blk[0].sold_rooms, av_blk[0].blocked_rooms, av_blk[0].available_rooms), (0, 3, 2))
            self.assertEqual((av_blk[1].sold_rooms, av_blk[1].blocked_rooms, av_blk[1].available_rooms), (0, 2, 3))

            # Unblock 2 on d1 only -> d1 becomes Blocked=1, Avail=4; d2 stays Blocked=2, Avail=3
            res = unblock_property_rooms(
                RoomBlockUnblockRequest(
                    property_id=self.prop_a.id,
                    room_type_id="deluxe-room",
                    quantity=2,
                    start_date=d1,
                    end_date=d1,
                ),
                req_a,
                session_ctx=sess_a,
                db=self.db,
            )
            self.assertEqual(res.unblocked_quantity, 2)
            self.assertEqual((res.dates[0].blocked_rooms, res.dates[0].available_rooms), (1, 4))
            self.assertTrue(php_mock.called)

            g_after_u = get_rates_grid(req_a, start_date=d1, days=2, property_id=self.prop_a.id, session_ctx=sess_a, db=self.db)
            av_u = next(r for r in g_after_u.room_types if r.id == "deluxe-room").availability
            self.assertEqual((av_u[0].blocked_rooms, av_u[0].available_rooms), (1, 4))
            self.assertEqual((av_u[1].blocked_rooms, av_u[1].available_rooms), (2, 3))

            # Scenario H: Invalid unblock (Blocked=1 on d1, attempt 2) -> 422, DB unchanged
            with self.assertRaises(HTTPException) as bad_u:
                unblock_property_rooms(
                    RoomBlockUnblockRequest(
                        property_id=self.prop_a.id,
                        room_type_id="deluxe-room",
                        quantity=2,
                        start_date=d1,
                        end_date=d1,
                    ),
                    req_a,
                    session_ctx=sess_a,
                    db=self.db,
                )
            self.assertEqual(bad_u.exception.status_code, 422)

            # Scenario I: Overbooking prevention (Total=5, Blocked=1, Book 4 OK, then Book 1 -> 422)
            create_live_booking(
                CreateBookingRequest(
                    property_id=self.prop_a.id,
                    room_type_id="deluxe-room",
                    rate_plan_id="ep-dbl",
                    checkin_date=d1,
                    checkout_date=d2,
                    num_rooms=4,
                    pax=4,
                    num_adults=4,
                    num_children=0,
                    customer_name="Four Rooms",
                ),
                _user=self.owner_a,
                db=self.db,
            )
            with self.assertRaises(HTTPException) as over_bk:
                create_live_booking(
                    CreateBookingRequest(
                        property_id=self.prop_a.id,
                        room_type_id="deluxe-room",
                        rate_plan_id="ep-dbl",
                        checkin_date=d1,
                        checkout_date=d2,
                        num_rooms=1,
                        pax=1,
                        num_adults=1,
                        num_children=0,
                        customer_name="Overbook Attempt",
                    ),
                    _user=self.owner_a,
                    db=self.db,
                )
            self.assertEqual(over_bk.exception.status_code, 422)

            # Scenario K: Cross-property unblock rejected (403)
            with self.assertRaises(HTTPException) as cross_u:
                unblock_property_rooms(
                    RoomBlockUnblockRequest(
                        property_id=self.prop_a.id,
                        room_type_id="deluxe-room",
                        quantity=1,
                        start_date=d1,
                        end_date=d1,
                    ),
                    req_b,
                    session_ctx=sess_b,
                    db=self.db,
                )
            self.assertEqual(cross_u.exception.status_code, 403)

            # Missing room_blocks table returns 503 safely
            with patch("app.services.inventory_service.has_room_blocks_table", return_value=False):
                with self.assertRaises(HTTPException) as missing_tbl:
                    unblock_property_rooms(
                        RoomBlockUnblockRequest(
                            property_id=self.prop_a.id,
                            room_type_id="deluxe-room",
                            quantity=1,
                            start_date=d1,
                            end_date=d1,
                        ),
                        req_a,
                        session_ctx=sess_a,
                        db=self.db,
                    )
                self.assertEqual(missing_tbl.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()

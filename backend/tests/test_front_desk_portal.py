"""Regression tests for Front Desk Hotel Staff Dashboard, Rooms Inventory, Rates, and property isolation."""

import inspect
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request
from starlette.responses import Response

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import (
    DailyInventory,
    DailyRate,
    HotelPermission,
    HotelRole,
    HotelRolePermission,
    HotelSubUser,
    Property,
    RatePlan,
    RoomType,
    User,
)
from app.routers.auth import hotel_owner_login
from app.routers.hotel_staff_portal import (
    staff_bookings,
    staff_dashboard,
    staff_get_rates,
    staff_get_rooms_inventory,
    staff_publish_rates,
    staff_rooms,
    staff_save_rooms_inventory,
)
from app.schemas import (
    LoginRequest,
    PublishRatesRequest,
    RateUpdateItem,
    RoomInventoryUpdateItem,
    SaveRoomsInventoryRequest,
)
from app.security import hash_password
from app.services.sub_users import (
    HOTEL_STAFF_SESSION_COOKIE_NAME,
    get_current_hotel_staff_context,
    require_hotel_staff_permission,
)


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        headers.append((b"cookie", cookie_str.encode("latin-1")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/hotel-staff",
        "raw_path": b"/api/hotel-staff",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("localhost", 8000),
    }
    return Request(scope)


def _extract_cookies(response: Response) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for raw_hdr in response.headers.getlist("set-cookie"):
        nv = raw_hdr.split(";", 1)[0]
        if "=" in nv:
            k, v = nv.split("=", 1)
            cookies[k.strip()] = v.strip()
    return cookies


class TestFrontDeskPortalWorkflow(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS ota_channels ("
                    "channel_id INTEGER PRIMARY KEY, name TEXT)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS reservations ("
                    "reservation_id INTEGER PRIMARY KEY, booking_reference TEXT, "
                    "property_id INTEGER, channel_id INTEGER, guest_name TEXT, "
                    "guest_email TEXT, guest_phone TEXT, check_in_date TEXT, "
                    "check_out_date TEXT, nights INTEGER, total_adults INTEGER, "
                    "total_children INTEGER, gross_total_amount REAL, "
                    "ota_commission_amount REAL, net_property_revenue REAL, "
                    "payment_status TEXT, booking_status TEXT, created_at TEXT)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO reservations VALUES "
                    "(1, 'BK-101', 101, NULL, 'Guest 101', 'g101@example.com', '999', "
                    "NULL, NULL, 1, 2, 0, 3500, 0, 3500, 'paid', 'confirmed', '2026-12-15 10:00:00'), "
                    "(2, 'BK-102', 102, NULL, 'Guest 102', 'g102@example.com', '888', "
                    "NULL, NULL, 1, 2, 0, 8000, 0, 8000, 'paid', 'confirmed', '2026-12-15 10:00:00')"
                )
            )
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionLocal()

        prop1 = Property(id=101, name="Property One", city="Chennai", state="TN", slug="prop-one", is_active=True)
        prop2 = Property(id=102, name="Property Two", city="Madurai", state="TN", slug="prop-two", is_active=True)
        self.db.add_all([prop1, prop2])
        self.db.flush()

        owner = User(
            id=10,
            property_id=101,
            full_name="Owner One",
            username="owner_fd",
            email="owner_fd@example.com",
            phone_number="9999999999",
            password_hash=hash_password("OwnerPass@123"),
            role="hotel_owner",
            permissions_json=[],
            account_status="active",
        )
        self.db.add(owner)
        self.db.flush()

        rt1 = RoomType(id=1, property_id=101, code="DLX", name="Deluxe Room", total_rooms=5, sort_order=1)
        rt2 = RoomType(id=2, property_id=102, code="SUI", name="Suite Room", total_rooms=3, sort_order=1)
        self.db.add_all([rt1, rt2])
        self.db.flush()

        rp1 = RatePlan(id=1, property_id=101, room_type_id=1, code="DLX-CP", label="CP", is_bold=True, base_rate=3500)
        rp2 = RatePlan(id=2, property_id=102, room_type_id=2, code="SUI-CP", label="CP", is_bold=True, base_rate=8000)
        self.db.add_all([rp1, rp2])
        self.db.flush()

        today = date.today()
        for i in range(7):
            d = today + timedelta(days=i)
            self.db.add(DailyInventory(room_type_id=1, stay_date=d, available_rooms=5))
            self.db.add(DailyRate(rate_plan_id=1, stay_date=d, rate=3500))
            self.db.add(DailyInventory(room_type_id=2, stay_date=d, available_rooms=3))
            self.db.add(DailyRate(rate_plan_id=2, stay_date=d, rate=8000))

        perms = [
            HotelPermission(code="dashboard.view", module="dashboard", action="view", label="Dashboard"),
            HotelPermission(code="rooms.view", module="rooms", action="view", label="View Rooms"),
            HotelPermission(code="rooms.edit", module="rooms", action="edit", label="Edit Rooms"),
            HotelPermission(code="rates.view", module="rates", action="view", label="View Rates"),
            HotelPermission(code="rates.publish", module="rates", action="publish", label="Publish Rates"),
            HotelPermission(code="reservations.view", module="reservations", action="view", label="View Reservations"),
        ]
        self.db.add_all(perms)
        self.db.flush()

        fd_role = HotelRole(
            property_id=101,
            name="Front Desk",
            slug="front-desk",
            description="Front Desk Staff",
            is_active=True,
            created_by_user_id=owner.id,
        )
        limited_role = HotelRole(
            property_id=101,
            name="Housekeeping",
            slug="housekeeping",
            description="Dashboard Only",
            is_active=True,
            created_by_user_id=owner.id,
        )
        self.db.add_all([fd_role, limited_role])
        self.db.flush()

        for p in perms:
            self.db.add(HotelRolePermission(role_id=fd_role.id, permission_id=p.id))
        self.db.add(HotelRolePermission(role_id=limited_role.id, permission_id=perms[0].id))

        self.db.add(
            HotelSubUser(
                property_id=101,
                full_name="Front Desk User",
                username="frontdesk1",
                email="frontdesk1@example.com",
                phone_number="8888888881",
                password_hash=hash_password("DeskPass@123"),
                role_id=fd_role.id,
                account_status="active",
                created_by_user_id=owner.id,
            )
        )
        self.db.add(
            HotelSubUser(
                property_id=101,
                full_name="Limited User",
                username="limited1",
                email="limited1@example.com",
                phone_number="8888888882",
                password_hash=hash_password("DeskPass@123"),
                role_id=limited_role.id,
                account_status="active",
                created_by_user_id=owner.id,
            )
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_front_desk_dashboard_rooms_inventory_and_rates_and_isolation(self):
        resp = Response()
        login_res = hotel_owner_login(
            LoginRequest(identifier="frontdesk1", password="DeskPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        self.assertEqual(login_res.account_type, "hotel_sub_user")
        cookies = _extract_cookies(resp)
        self.assertIn(HOTEL_STAFF_SESSION_COOKIE_NAME, cookies)

        req = _make_request({HOTEL_STAFF_SESSION_COOKIE_NAME: cookies[HOTEL_STAFF_SESSION_COOKIE_NAME]})

        # Resolve Front Desk DB permissions via actual dependency
        def _perm_ctx(perm_code: str):
            sub_user, role, prop, _sess, perms = get_current_hotel_staff_context(req, self.db)
            return require_hotel_staff_permission(perm_code)((sub_user, role, prop, _sess, perms))

        ctx_dash = _perm_ctx("dashboard.view")
        dash = staff_dashboard(property_id=None, ctx=ctx_dash, db=self.db)
        self.assertEqual(dash["property"]["id"], 101)

        ctx_rooms = _perm_ctx("rooms.view")
        rooms = staff_rooms(property_id=None, ctx=ctx_rooms, db=self.db)
        self.assertEqual(len(rooms["rooms"]), 1)
        self.assertEqual(rooms["rooms"][0]["name"], "Deluxe Room")

        # Rooms Inventory GET (with start_date=None default and explicit days=7)
        inv = staff_get_rooms_inventory(
            request=req,
            start_date=None,
            days=7,
            property_id=None,
            ctx=ctx_rooms,
            db=self.db,
        )
        self.assertEqual(len(inv.room_types), 1)
        self.assertEqual(inv.room_types[0].id, "DLX")

        # Rooms Inventory PUT: verifies cross-property 403 and exact signature forwarding
        ctx_rooms_edit = _perm_ctx("rooms.edit")
        with self.assertRaises(HTTPException) as ctx_inv_cross:
            staff_save_rooms_inventory(
                request=req,
                payload=SaveRoomsInventoryRequest(
                    property_id=102,
                    updates=[
                        RoomInventoryUpdateItem(
                            room_type_id="DLX",
                            stay_date=date.today(),
                            available_rooms=4,
                        )
                    ],
                ),
                property_id=None,
                ctx=ctx_rooms_edit,
                db=self.db,
            )
        self.assertEqual(ctx_inv_cross.exception.status_code, 403)

        orig_save = __import__("app.routers.rooms", fromlist=["save_rooms_inventory"]).save_rooms_inventory
        with patch(
            "app.routers.hotel_staff_portal.rooms_router.save_rooms_inventory",
            side_effect=lambda **kw: (inspect.signature(orig_save).bind(**kw), {"updated_count": 1})[1],
        ) as mock_save:
            save_inv = staff_save_rooms_inventory(
                request=req,
                payload=SaveRoomsInventoryRequest(
                    updates=[
                        RoomInventoryUpdateItem(
                            room_type_id="DLX",
                            stay_date=date.today(),
                            available_rooms=4,
                        )
                    ]
                ),
                property_id=None,
                ctx=ctx_rooms_edit,
                db=self.db,
            )
        self.assertEqual(save_inv["updated_count"], 1)
        self.assertEqual(mock_save.call_args.kwargs["payload"].property_id, 101)

        # Rates GET (with start_date=None default)
        ctx_rates = _perm_ctx("rates.view")
        rates = staff_get_rates(
            request=req,
            start_date=None,
            days=7,
            property_id=None,
            ctx=ctx_rates,
            db=self.db,
        )
        self.assertEqual(rates.property.id, 101)
        self.assertEqual(rates.room_types[0].id, "DLX")

        # Rates Publish PUT: verifies cross-property 403 and exact signature forwarding
        ctx_rates_pub = _perm_ctx("rates.publish")
        with self.assertRaises(HTTPException) as ctx_pub_cross:
            staff_publish_rates(
                request=req,
                payload=PublishRatesRequest(
                    property_id=102,
                    updates=[
                        RateUpdateItem(
                            rate_plan_id="DLX-CP",
                            room_type_id="DLX",
                            stay_date=date.today(),
                            rate=4200,
                        )
                    ],
                ),
                property_id=None,
                ctx=ctx_rates_pub,
                db=self.db,
            )
        self.assertEqual(ctx_pub_cross.exception.status_code, 403)

        orig_pub = __import__("app.routers.rates", fromlist=["publish_rates"]).publish_rates
        with patch(
            "app.routers.hotel_staff_portal.rates_router.publish_rates",
            side_effect=lambda **kw: (inspect.signature(orig_pub).bind(**kw), {"updated_count": 1})[1],
        ) as mock_pub:
            pub = staff_publish_rates(
                request=req,
                payload=PublishRatesRequest(
                    updates=[
                        RateUpdateItem(
                            rate_plan_id="DLX-CP",
                            room_type_id="DLX",
                            stay_date=date.today(),
                            rate=4200,
                        )
                    ]
                ),
                property_id=None,
                ctx=ctx_rates_pub,
                db=self.db,
            )
        self.assertEqual(pub["updated_count"], 1)
        self.assertEqual(mock_pub.call_args.kwargs["payload"].property_id, 101)

        # Reservations GET (verifies search="" forwarding and property scoping)
        ctx_bookings = _perm_ctx("reservations.view")
        bookings_res = staff_bookings(
            property_id=None,
            status_filter="all",
            ctx=ctx_bookings,
            db=self.db,
        )
        self.assertEqual(bookings_res["property_id"], 101)
        self.assertIn("bookings", bookings_res)
        self.assertEqual(len(bookings_res["bookings"]), 1)
        self.assertEqual(bookings_res["bookings"][0]["booking_id"], "BK-101")

        with self.assertRaises(HTTPException) as ctx4:
            staff_bookings(property_id=102, status_filter="all", ctx=ctx_bookings, db=self.db)
        self.assertEqual(ctx4.exception.status_code, 403)

        # Cross-property isolation: requesting property 102 MUST raise 403
        with self.assertRaises(HTTPException) as ctx1:
            staff_dashboard(property_id=102, ctx=ctx_dash, db=self.db)
        self.assertEqual(ctx1.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx2:
            staff_get_rooms_inventory(
                request=req, start_date=None, days=7, property_id=102, ctx=ctx_rooms, db=self.db
            )
        self.assertEqual(ctx2.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx3:
            staff_get_rates(
                request=req, start_date=None, days=7, property_id=102, ctx=ctx_rates, db=self.db
            )
        self.assertEqual(ctx3.exception.status_code, 403)

    def test_staff_without_rooms_or_rates_permissions_gets_403(self):
        resp = Response()
        hotel_owner_login(
            LoginRequest(identifier="limited1", password="DeskPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        cookies = _extract_cookies(resp)
        req = _make_request({HOTEL_STAFF_SESSION_COOKIE_NAME: cookies[HOTEL_STAFF_SESSION_COOKIE_NAME]})

        def _perm_ctx(perm_code: str):
            sub_user, role, prop, _sess, perms = get_current_hotel_staff_context(req, self.db)
            return require_hotel_staff_permission(perm_code)((sub_user, role, prop, _sess, perms))

        ctx_dash = _perm_ctx("dashboard.view")
        dash = staff_dashboard(property_id=None, ctx=ctx_dash, db=self.db)
        self.assertEqual(dash["property"]["id"], 101)

        with self.assertRaises(HTTPException) as ctx_r:
            _perm_ctx("rooms.view")
        self.assertEqual(ctx_r.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_rt:
            _perm_ctx("rates.view")
        self.assertEqual(ctx_rt.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_bk:
            _perm_ctx("reservations.view")
        self.assertEqual(ctx_bk.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

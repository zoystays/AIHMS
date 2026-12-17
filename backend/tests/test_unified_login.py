"""Unit tests for unified role-based login on Super Admin and Hotel Owner login endpoints."""

import sys
import unittest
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
from app.models import (
    HotelPermission,
    HotelRole,
    HotelRolePermission,
    HotelSubUser,
    PlatformPermission,
    PlatformRole,
    PlatformRolePermission,
    PlatformSubUser,
    Property,
    User,
)
from app.routers.auth import hotel_owner_login, login
from app.schemas import LoginRequest
from app.security import HOTEL_OWNER_SESSION_COOKIE_NAME, SESSION_COOKIE_NAME, get_current_session, hash_password
from app.services.sub_users import (
    HOTEL_STAFF_SESSION_COOKIE_NAME,
    PLATFORM_SESSION_COOKIE_NAME,
    get_current_hotel_staff_context,
    get_current_platform_context,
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
        "method": "POST",
        "scheme": "http",
        "path": "/api/auth/login",
        "raw_path": b"/api/auth/login",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 55555),
        "server": ("localhost", 8000),
    }
    return Request(scope)


def _extract_cookies(response: Response) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for raw_hdr in response.headers.getlist("set-cookie"):
        name_val = raw_hdr.split(";", 1)[0]
        if "=" in name_val:
            k, v = name_val.split("=", 1)
            cookies[k.strip()] = v.strip()
    return cookies


class TestUnifiedRoleLogin(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionLocal()

        self.prop1 = Property(
            id=101,
            name="Test Property One",
            city="Chennai",
            state="TN",
            slug="test-property-one",
            is_active=True,
        )
        self.prop2 = Property(
            id=102,
            name="Test Property Two",
            city="Madurai",
            state="TN",
            slug="test-property-two",
            is_active=True,
        )
        self.db.add_all([self.prop1, self.prop2])
        self.db.flush()

        self.super_admin = User(
            id=1,
            property_id=101,
            full_name="Super Admin",
            username="superadmin",
            email="superadmin@example.com",
            phone_number="9999999999",
            password_hash=hash_password("SuperPass@123"),
            role="super_admin",
            permissions_json=[],
            account_status="active",
        )
        self.hotel_owner = User(
            id=2,
            property_id=101,
            full_name="Hotel Owner",
            username="owner101",
            email="owner101@example.com",
            phone_number="8888888888",
            password_hash=hash_password("OwnerPass@123"),
            role="hotel_owner",
            permissions_json=[],
            account_status="active",
        )
        self.db.add_all([self.super_admin, self.hotel_owner])
        self.db.flush()

        p_perm = PlatformPermission(code="platform.hotels.view", module="hotels", action="view", label="View Hotels")
        p_role = PlatformRole(
            name="Support Agent",
            slug="support-agent",
            description="Support",
            is_active=True,
            created_by_user_id=self.super_admin.id,
        )
        self.db.add_all([p_perm, p_role])
        self.db.flush()
        self.db.add(PlatformRolePermission(role_id=p_role.id, permission_id=p_perm.id))

        self.p_active = PlatformSubUser(
            full_name="Platform Active",
            username="plat_active",
            email="plat_active@example.com",
            phone_number="7777777771",
            password_hash=hash_password("PlatPass@123"),
            role_id=p_role.id,
            account_status="active",
            created_by_user_id=self.super_admin.id,
        )
        self.p_pending = PlatformSubUser(
            full_name="Platform Pending",
            username="plat_pending",
            email="plat_pending@example.com",
            phone_number="7777777772",
            password_hash=hash_password("PlatPass@123"),
            role_id=p_role.id,
            account_status="pending",
            created_by_user_id=self.super_admin.id,
        )
        self.p_suspended = PlatformSubUser(
            full_name="Platform Suspended",
            username="plat_suspended",
            email="plat_suspended@example.com",
            phone_number="7777777773",
            password_hash=hash_password("PlatPass@123"),
            role_id=p_role.id,
            account_status="suspended",
            created_by_user_id=self.super_admin.id,
        )
        self.p_dup = PlatformSubUser(
            full_name="Duplicate Platform",
            username="superadmin",
            email="dup_plat@example.com",
            phone_number="7777777774",
            password_hash=hash_password("SuperPass@123"),
            role_id=p_role.id,
            account_status="active",
            created_by_user_id=self.super_admin.id,
        )
        self.db.add_all([self.p_active, self.p_pending, self.p_suspended, self.p_dup])

        h_perm = HotelPermission(code="hotel.rooms.view", module="rooms", action="view", label="View Rooms")
        h_role = HotelRole(
            property_id=101,
            name="Front Desk",
            slug="front-desk",
            description="Desk",
            is_active=True,
            created_by_user_id=self.hotel_owner.id,
        )
        self.db.add_all([h_perm, h_role])
        self.db.flush()
        self.db.add(HotelRolePermission(role_id=h_role.id, permission_id=h_perm.id))

        self.h_active = HotelSubUser(
            property_id=101,
            full_name="Staff Active",
            username="staff_active",
            email="staff_active@example.com",
            phone_number="6666666661",
            password_hash=hash_password("StaffPass@123"),
            role_id=h_role.id,
            account_status="active",
            created_by_user_id=self.hotel_owner.id,
        )
        self.h_pending = HotelSubUser(
            property_id=101,
            full_name="Staff Pending",
            username="staff_pending",
            email="staff_pending@example.com",
            phone_number="6666666662",
            password_hash=hash_password("StaffPass@123"),
            role_id=h_role.id,
            account_status="pending",
            created_by_user_id=self.hotel_owner.id,
        )
        self.h_suspended = HotelSubUser(
            property_id=101,
            full_name="Staff Suspended",
            username="staff_suspended",
            email="staff_suspended@example.com",
            phone_number="6666666663",
            password_hash=hash_password("StaffPass@123"),
            role_id=h_role.id,
            account_status="suspended",
            created_by_user_id=self.hotel_owner.id,
        )
        self.db.add_all([self.h_active, self.h_pending, self.h_suspended])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_super_admin_login_preserves_super_admin_flow(self):
        resp = Response()
        res = login(
            LoginRequest(identifier="superadmin@example.com", password="SuperPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        self.assertEqual(res.account_type, "SUPER_ADMIN")
        self.assertEqual(res.redirect_to, "/admin/dashboard")
        self.assertIsNotNone(res.user)
        cookies = _extract_cookies(resp)
        self.assertIn(SESSION_COOKIE_NAME, cookies)
        self.assertNotIn(PLATFORM_SESSION_COOKIE_NAME, cookies)

    def test_platform_sub_user_logs_in_via_super_admin_endpoint_and_is_isolated(self):
        resp = Response()
        res = login(
            LoginRequest(identifier="plat_active", password="PlatPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        self.assertEqual(res.account_type, "platform_sub_user")
        self.assertEqual(res.redirect_to, "/platform/dashboard")
        self.assertIsNotNone(res.platform_user)
        self.assertIsNone(res.user)
        cookies = _extract_cookies(resp)
        self.assertIn(PLATFORM_SESSION_COOKIE_NAME, cookies)
        self.assertNotIn(SESSION_COOKIE_NAME, cookies)

        # Platform token works on platform context
        plat_req = _make_request({PLATFORM_SESSION_COOKIE_NAME: cookies[PLATFORM_SESSION_COOKIE_NAME]})
        ctx_user, _, _, perms = get_current_platform_context(plat_req, self.db)
        self.assertEqual(ctx_user.id, self.p_active.id)
        self.assertEqual(perms, ["platform.hotels.view"])

        # Platform token MUST NOT authenticate Super Admin or Hotel Staff endpoints
        with self.assertRaises(HTTPException) as ctx_sa:
            get_current_session(plat_req, self.db)
        self.assertEqual(ctx_sa.exception.status_code, 401)

        with self.assertRaises(HTTPException) as ctx_hs:
            get_current_hotel_staff_context(plat_req, self.db)
        self.assertEqual(ctx_hs.exception.status_code, 401)

    def test_super_admin_login_rejects_invalid_pending_suspended_and_ambiguous(self):
        with self.assertRaises(HTTPException) as ctx_bad:
            login(
                LoginRequest(identifier="plat_active", password="WrongPassword!"),
                _make_request(),
                Response(),
                self.db,
            )
        self.assertEqual(ctx_bad.exception.status_code, 401)

        with self.assertRaises(HTTPException) as ctx_pend:
            login(
                LoginRequest(identifier="plat_pending", password="PlatPass@123"),
                _make_request(),
                Response(),
                self.db,
            )
        self.assertEqual(ctx_pend.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_susp:
            login(
                LoginRequest(identifier="plat_suspended", password="PlatPass@123"),
                _make_request(),
                Response(),
                self.db,
            )
        self.assertEqual(ctx_susp.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_amb:
            login(
                LoginRequest(identifier="superadmin", password="SuperPass@123"),
                _make_request(),
                Response(),
                self.db,
            )
        self.assertEqual(ctx_amb.exception.status_code, 409)

    def test_hotel_owner_login_preserves_hotel_owner_flow(self):
        resp = Response()
        res = hotel_owner_login(
            LoginRequest(identifier="owner101@example.com", password="OwnerPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        self.assertEqual(res.account_type, "HOTEL_OWNER")
        self.assertEqual(res.redirect_to, "/hotel/dashboard")
        self.assertIsNotNone(res.user)
        cookies = _extract_cookies(resp)
        self.assertIn(HOTEL_OWNER_SESSION_COOKIE_NAME, cookies)
        self.assertNotIn(HOTEL_STAFF_SESSION_COOKIE_NAME, cookies)

    def test_hotel_staff_logs_in_via_hotel_owner_endpoint_and_is_isolated(self):
        resp = Response()
        res = hotel_owner_login(
            LoginRequest(identifier="staff_active", password="StaffPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        self.assertEqual(res.account_type, "hotel_sub_user")
        self.assertEqual(res.redirect_to, "/hotel/staff/dashboard")
        self.assertIsNotNone(res.hotel_staff_user)
        self.assertEqual(res.hotel_staff_user["property_id"], 101)
        self.assertIsNone(res.user)
        cookies = _extract_cookies(resp)
        self.assertIn(HOTEL_STAFF_SESSION_COOKIE_NAME, cookies)
        self.assertNotIn(SESSION_COOKIE_NAME, cookies)

        staff_req = _make_request({HOTEL_STAFF_SESSION_COOKIE_NAME: cookies[HOTEL_STAFF_SESSION_COOKIE_NAME]})
        staff_user, _, prop, _, perms = get_current_hotel_staff_context(staff_req, self.db)
        self.assertEqual(staff_user.id, self.h_active.id)
        self.assertEqual(prop.id, 101)
        self.assertEqual(perms, ["hotel.rooms.view"])

        # Hotel Staff token MUST NOT authenticate Platform or Super Admin/Hotel Owner endpoints
        with self.assertRaises(HTTPException) as ctx_u:
            get_current_session(staff_req, self.db)
        self.assertEqual(ctx_u.exception.status_code, 401)

        with self.assertRaises(HTTPException) as ctx_p:
            get_current_platform_context(staff_req, self.db)
        self.assertEqual(ctx_p.exception.status_code, 401)

    def test_hotel_owner_login_rejects_invalid_pending_and_suspended_staff(self):
        with self.assertRaises(HTTPException) as ctx_bad:
            hotel_owner_login(
                LoginRequest(identifier="staff_active", password="WrongPassword!"),
                _make_request(),
                Response(),
                self.db,
            )
        self.assertEqual(ctx_bad.exception.status_code, 401)

        with self.assertRaises(HTTPException) as ctx_pend:
            hotel_owner_login(
                LoginRequest(identifier="staff_pending", password="StaffPass@123"),
                _make_request(),
                Response(),
                self.db,
            )
        self.assertEqual(ctx_pend.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_susp:
            hotel_owner_login(
                LoginRequest(identifier="staff_suspended", password="StaffPass@123"),
                _make_request(),
                Response(),
                self.db,
            )
        self.assertEqual(ctx_susp.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

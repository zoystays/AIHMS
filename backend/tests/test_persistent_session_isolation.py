"""Comprehensive tests for persistent sessions, refresh token rotation, cross-role isolation, and username/email login."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
from app.models import (
    AuthSession,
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
from app.routers.auth import (
    get_hotel_owner_me,
    get_me,
    hotel_owner_login,
    hotel_owner_logout,
    login,
    logout,
    refresh_hotel_owner_session,
    refresh_super_admin_session,
)
from app.routers.hotel_admin import _resolve_owner_property
from app.routers.hotel_staff_auth import hotel_staff_logout, hotel_staff_me, hotel_staff_refresh
from app.routers.platform_auth import platform_logout, platform_me, platform_refresh
from app.routers.super_admin import enter_hotel_access_mode
from app.schemas import LoginRequest
from app.security import (
    HOTEL_ACCESS_COOKIE_NAME,
    HOTEL_OWNER_REFRESH_COOKIE_NAME,
    HOTEL_OWNER_SESSION_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    get_core_session,
    get_current_session,
    get_hotel_owner_session,
    hash_password,
)
from app.services.sub_users import (
    HOTEL_STAFF_REFRESH_COOKIE_NAME,
    HOTEL_STAFF_SESSION_COOKIE_NAME,
    PLATFORM_REFRESH_COOKIE_NAME,
    PLATFORM_SESSION_COOKIE_NAME,
    get_current_hotel_staff_context,
    get_current_platform_context,
)


def _make_request(
    cookies: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    path: str = "/api/auth/login",
) -> Request:
    raw_headers: list[tuple[bytes, bytes]] = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items() if v)
        if cookie_str:
            raw_headers.append((b"cookie", cookie_str.encode("latin-1")))
    if headers:
        for k, v in headers.items():
            raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 55555),
        "server": ("localhost", 8000),
    }
    return Request(scope)


def _apply_set_cookies(jar: dict[str, str], response: Response) -> dict[str, str]:
    headers_by_name: dict[str, str] = {}
    for raw_hdr in response.headers.getlist("set-cookie"):
        name_val = raw_hdr.split(";", 1)[0]
        if "=" in name_val:
            ck, cv = name_val.split("=", 1)
            ck = ck.strip()
            cv = cv.strip().strip('"')
            headers_by_name[ck] = raw_hdr
            if not cv or "max-age=0" in raw_hdr.lower():
                jar.pop(ck, None)
            else:
                jar[ck] = cv
    return headers_by_name


class TestPersistentSessionIsolation(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = self.SessionLocal()

        self.prop = Property(
            id=901,
            name="Isolated Test Resort",
            city="Kochi",
            state="Kerala",
            slug="isolated-test-resort",
            is_active=True,
        )
        self.db.add(self.prop)
        self.db.flush()

        pw = hash_password("TestPass@123")
        self.super_admin = User(
            username="sa_iso",
            full_name="SA Isolated",
            email="sa_iso@example.com",
            phone_number="+919900000001",
            password_hash=pw,
            role="SUPER_ADMIN",
            account_status="active",
        )
        self.hotel_owner = User(
            username="owner_iso",
            full_name="Owner Isolated",
            email="owner_iso@example.com",
            phone_number="+919900000002",
            password_hash=pw,
            role="HOTEL_OWNER",
            property_id=self.prop.id,
            account_status="active",
        )
        self.db.add_all([self.super_admin, self.hotel_owner])
        self.db.flush()
        self.prop.owner_id = self.hotel_owner.id

        p_role = PlatformRole(
            name="Platform Ops",
            slug="platform-ops",
            is_active=True,
            created_by_user_id=self.super_admin.id,
        )
        h_role = HotelRole(
            property_id=self.prop.id,
            name="Front Desk",
            slug="front-desk",
            is_active=True,
            created_by_user_id=self.hotel_owner.id,
        )
        self.db.add_all([p_role, h_role])
        self.db.flush()

        p_perm = PlatformPermission(
            code="dashboard.view",
            module="dashboard",
            action="view",
            label="View Dashboard",
        )
        h_perm = HotelPermission(
            code="bookings.view",
            module="bookings",
            action="view",
            label="View Bookings",
        )
        self.db.add_all([p_perm, h_perm])
        self.db.flush()
        self.db.add_all([
            PlatformRolePermission(role_id=p_role.id, permission_id=p_perm.id),
            HotelRolePermission(role_id=h_role.id, permission_id=h_perm.id),
        ])

        self.platform_sub = PlatformSubUser(
            full_name="Platform Sub",
            username="plat_iso",
            email="plat_iso@example.com",
            phone_number="+919900000003",
            password_hash=pw,
            role_id=p_role.id,
            account_status="active",
            created_by_user_id=self.super_admin.id,
        )
        self.hotel_staff = HotelSubUser(
            property_id=self.prop.id,
            full_name="Hotel Staff",
            username="staff_iso",
            email="staff_iso@example.com",
            phone_number="+919900000004",
            password_hash=pw,
            role_id=h_role.id,
            account_status="active",
            created_by_user_id=self.hotel_owner.id,
        )
        self.db.add_all([self.platform_sub, self.hotel_staff])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_01_to_06_username_and_email_login_all_roles(self):
        r1 = login(LoginRequest(identifier="sa_iso@example.com", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(r1.account_type, "SUPER_ADMIN")
        r2 = login(LoginRequest(identifier="sa_iso", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(r2.account_type, "SUPER_ADMIN")

        r3 = hotel_owner_login(LoginRequest(identifier="owner_iso@example.com", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(r3.account_type, "HOTEL_OWNER")
        r4 = hotel_owner_login(LoginRequest(identifier="owner_iso", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(r4.account_type, "HOTEL_OWNER")

        r5 = login(LoginRequest(identifier="plat_iso", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(r5.account_type, "platform_sub_user")

        r6 = hotel_owner_login(LoginRequest(identifier="staff_iso", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(r6.account_type, "hotel_sub_user")

    def test_07_persistent_cookies_even_without_remember_me(self):
        jar: dict[str, str] = {}
        resp = Response()
        login(
            LoginRequest(identifier="sa_iso", password="TestPass@123", remember_me=False),
            _make_request(),
            resp,
            self.db,
        )
        hdrs = _apply_set_cookies(jar, resp)
        self.assertIn("Max-Age=", hdrs[SESSION_COOKIE_NAME])
        self.assertIn("Max-Age=", hdrs[REFRESH_COOKIE_NAME])
        self.assertIn("HttpOnly", hdrs[REFRESH_COOKIE_NAME])

        resp_rem = Response()
        hotel_owner_login(
            LoginRequest(identifier="owner_iso", password="TestPass@123", remember_me=True),
            _make_request(),
            resp_rem,
            self.db,
        )
        hdrs_rem = _apply_set_cookies(jar, resp_rem)
        self.assertIn("Max-Age=604800", hdrs_rem[HOTEL_OWNER_REFRESH_COOKIE_NAME])

    def test_08_09_refresh_rotation_and_replay_rejection(self):
        jar: dict[str, str] = {}
        resp = Response()
        login(
            LoginRequest(identifier="sa_iso", password="TestPass@123", remember_me=False),
            _make_request(),
            resp,
            self.db,
        )
        _apply_set_cookies(jar, resp)
        old_refresh = jar[REFRESH_COOKIE_NAME]
        old_access = jar[SESSION_COOKIE_NAME]

        # Simulate expired/missing access cookie, keeping only refresh cookie
        jar.pop(SESSION_COOKIE_NAME, None)
        with self.assertRaises(HTTPException) as unauth_ctx:
            get_core_session(_make_request(jar), self.db)
        self.assertEqual(unauth_ctx.exception.status_code, 401)

        # Refresh succeeds and rotates tokens
        ref_resp = Response()
        refresh_super_admin_session(_make_request(jar), ref_resp, self.db)
        _apply_set_cookies(jar, ref_resp)
        new_refresh = jar[REFRESH_COOKIE_NAME]
        new_access = jar[SESSION_COOKIE_NAME]
        self.assertNotEqual(new_refresh, old_refresh)
        self.assertNotEqual(new_access, old_access)

        # Old refresh token is now revoked and rejected (replay / concurrent second refresh)
        with self.assertRaises(HTTPException) as replay_ctx:
            refresh_super_admin_session(
                _make_request({REFRESH_COOKIE_NAME: old_refresh}), Response(), self.db
            )
        self.assertEqual(replay_ctx.exception.status_code, 401)

        # New access token works
        req_me = _make_request(jar)
        me = get_me(req_me, Response(), get_core_session(req_me, self.db), self.db)
        self.assertEqual(me.user.username, "sa_iso")

    def test_10_11_cross_role_session_isolation_all_four_portals(self):
        jar: dict[str, str] = {}
        for fn, ident in (
            (login, "sa_iso"),
            (hotel_owner_login, "owner_iso"),
            (login, "plat_iso"),
            (hotel_owner_login, "staff_iso"),
        ):
            r = Response()
            fn(LoginRequest(identifier=ident, password="TestPass@123"), _make_request(), r, self.db)
            _apply_set_cookies(jar, r)

        # All 4 cookies coexist in the exact same browser cookie jar
        self.assertIn(SESSION_COOKIE_NAME, jar)
        self.assertIn(HOTEL_OWNER_SESSION_COOKIE_NAME, jar)
        self.assertIn(PLATFORM_SESSION_COOKIE_NAME, jar)
        self.assertIn(HOTEL_STAFF_SESSION_COOKIE_NAME, jar)

        # All 4 /me endpoints resolve their own independent user
        sa_req = _make_request(jar)
        self.assertEqual(get_me(sa_req, Response(), get_core_session(sa_req, self.db), self.db).user.username, "sa_iso")
        ho_user, _ = get_hotel_owner_session(_make_request(jar), self.db)
        self.assertEqual(get_hotel_owner_me(Response(), ho_user, self.db).user.username, "owner_iso")
        self.assertEqual(platform_me(get_current_platform_context(_make_request(jar), self.db))["user"]["username"], "plat_iso")
        self.assertEqual(hotel_staff_me(get_current_hotel_staff_context(_make_request(jar), self.db))["user"]["username"], "staff_iso")

        # Shared hotel-admin dependency respects X-AIHMS-Portal header
        ho_hdr_req = _make_request(jar, headers={"X-AIHMS-Portal": "hotel_owner"})
        resolved_u, resolved_p = _resolve_owner_property(
            ho_hdr_req, self.prop.id, get_current_session(ho_hdr_req, self.db), self.db
        )
        self.assertEqual(resolved_u.username, "owner_iso")
        self.assertEqual(resolved_p.id, self.prop.id)

        # Refreshing Hotel Owner, Platform & Staff all rotate tokens independently and reject replay
        old_ho_ref = jar[HOTEL_OWNER_REFRESH_COOKIE_NAME]
        ho_ref_resp = Response()
        refresh_hotel_owner_session(_make_request(jar), ho_ref_resp, self.db)
        _apply_set_cookies(jar, ho_ref_resp)
        self.assertNotEqual(jar[HOTEL_OWNER_REFRESH_COOKIE_NAME], old_ho_ref)
        with self.assertRaises(HTTPException) as ho_rep:
            refresh_hotel_owner_session(
                _make_request({HOTEL_OWNER_REFRESH_COOKIE_NAME: old_ho_ref}), Response(), self.db
            )
        self.assertEqual(ho_rep.exception.status_code, 401)

        old_pl_ref = jar[PLATFORM_REFRESH_COOKIE_NAME]
        pr_resp = Response()
        platform_refresh(_make_request(jar), pr_resp, self.db)
        _apply_set_cookies(jar, pr_resp)
        self.assertNotEqual(jar[PLATFORM_REFRESH_COOKIE_NAME], old_pl_ref)
        with self.assertRaises(HTTPException) as pl_rep:
            platform_refresh(
                _make_request({PLATFORM_REFRESH_COOKIE_NAME: old_pl_ref}), Response(), self.db
            )
        self.assertEqual(pl_rep.exception.status_code, 401)

        old_st_ref = jar[HOTEL_STAFF_REFRESH_COOKIE_NAME]
        sr_resp = Response()
        hotel_staff_refresh(_make_request(jar), sr_resp, self.db)
        _apply_set_cookies(jar, sr_resp)
        self.assertNotEqual(jar[HOTEL_STAFF_REFRESH_COOKIE_NAME], old_st_ref)
        with self.assertRaises(HTTPException) as st_rep:
            hotel_staff_refresh(
                _make_request({HOTEL_STAFF_REFRESH_COOKIE_NAME: old_st_ref}), Response(), self.db
            )
        self.assertEqual(st_rep.exception.status_code, 401)

        # Logout Hotel Owner -> ONLY Hotel Owner is logged out; SA, Platform, Staff stay active!
        lo_ho_resp = Response()
        hotel_owner_logout(_make_request(jar), lo_ho_resp, self.db)
        _apply_set_cookies(jar, lo_ho_resp)
        with self.assertRaises(HTTPException):
            get_hotel_owner_session(_make_request(jar), self.db)
        self.assertEqual(get_me(_make_request(jar), Response(), get_core_session(_make_request(jar), self.db), self.db).user.username, "sa_iso")
        self.assertEqual(platform_me(get_current_platform_context(_make_request(jar), self.db))["user"]["username"], "plat_iso")
        self.assertEqual(hotel_staff_me(get_current_hotel_staff_context(_make_request(jar), self.db))["user"]["username"], "staff_iso")

        # Logout Super Admin -> Platform & Staff still active
        lo_sa_resp = Response()
        logout(_make_request(jar), lo_sa_resp, self.db)
        _apply_set_cookies(jar, lo_sa_resp)
        with self.assertRaises(HTTPException):
            get_core_session(_make_request(jar), self.db)
        self.assertEqual(platform_me(get_current_platform_context(_make_request(jar), self.db))["user"]["username"], "plat_iso")
        self.assertEqual(hotel_staff_me(get_current_hotel_staff_context(_make_request(jar), self.db))["user"]["username"], "staff_iso")

        # Logout Platform -> Hotel Staff still active
        lo_pl_resp = Response()
        platform_logout(_make_request(jar), lo_pl_resp, self.db)
        _apply_set_cookies(jar, lo_pl_resp)
        with self.assertRaises(HTTPException):
            get_current_platform_context(_make_request(jar), self.db)
        self.assertEqual(hotel_staff_me(get_current_hotel_staff_context(_make_request(jar), self.db))["user"]["username"], "staff_iso")

        # Logout Hotel Staff -> all 4 portals cleanly logged out
        lo_st_resp = Response()
        hotel_staff_logout(_make_request(jar), lo_st_resp, self.db)
        _apply_set_cookies(jar, lo_st_resp)
        with self.assertRaises(HTTPException):
            get_current_hotel_staff_context(_make_request(jar), self.db)

    def test_12_super_admin_hotel_access_mode_preserved_across_refresh(self):
        jar: dict[str, str] = {}
        r_login = Response()
        login(LoginRequest(identifier="sa_iso", password="TestPass@123"), _make_request(), r_login, self.db)
        _apply_set_cookies(jar, r_login)

        r_enter = Response()
        enter_hotel_access_mode(
            self.prop.id,
            _make_request(jar),
            r_enter,
            get_core_session(_make_request(jar), self.db),
            self.db,
        )
        _apply_set_cookies(jar, r_enter)
        self.assertIn(HOTEL_ACCESS_COOKIE_NAME, jar)

        r_ref = Response()
        ref_out = refresh_super_admin_session(_make_request(jar), r_ref, self.db)
        _apply_set_cookies(jar, r_ref)
        self.assertIsNotNone(ref_out.hotel_access)
        self.assertTrue(ref_out.hotel_access.is_super_admin_hotel_mode)
        self.assertEqual(ref_out.hotel_access.property_id, self.prop.id)

        sa_hdr_req = _make_request(jar, headers={"X-AIHMS-Portal": "super_admin"})
        resolved_u, resolved_p = _resolve_owner_property(
            sa_hdr_req, self.prop.id, get_current_session(sa_hdr_req, self.db), self.db
        )
        self.assertEqual(resolved_u.username, "sa_iso")
        self.assertEqual(resolved_p.id, self.prop.id)

    def test_13_wrong_portal_login_rejected(self):
        with self.assertRaises(HTTPException) as c1:
            login(LoginRequest(identifier="owner_iso", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(c1.exception.status_code, 401)

        with self.assertRaises(HTTPException) as c2:
            hotel_owner_login(LoginRequest(identifier="sa_iso", password="TestPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(c2.exception.status_code, 401)

    def test_14_expired_server_session_rejected_on_refresh(self):
        jar: dict[str, str] = {}
        r = Response()
        hotel_owner_login(LoginRequest(identifier="owner_iso", password="TestPass@123"), _make_request(), r, self.db)
        _apply_set_cookies(jar, r)

        sess = self.db.scalar(
            select(AuthSession).where(AuthSession.user_id == self.hotel_owner.id)
        )
        sess.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
        self.db.commit()

        with self.assertRaises(HTTPException) as exp_ctx:
            refresh_hotel_owner_session(_make_request(jar), Response(), self.db)
        self.assertEqual(exp_ctx.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()

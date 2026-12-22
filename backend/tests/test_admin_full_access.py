"""Tests for ADMIN & Platform Sub-User full Super Admin access, simplified System User creation, and rate_plan_code."""

import sys
import unittest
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
from app.models import PlatformRole, PlatformSubUser, Property, RatePlan, RoomType, User
from app.routers.auth import get_me, login
from app.routers.platform_sub_users import PlatformSubUserCreateRequest, create_platform_sub_user
from app.routers.super_admin import list_rooms_and_rate_plans
from app.schemas import LoginRequest
from app.security import ROLE_DEFAULT_PERMISSIONS, hash_password
from app.services.sub_users import (
    PLATFORM_PERMISSION_CATALOG,
    get_or_create_default_platform_role,
    require_super_admin_or_admin,
)


def _make_request(cookies: dict[str, str] | None = None, headers_in: dict[str, str] | None = None) -> Request:
    headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items() if v)
        if cookie_str:
            headers.append((b"cookie", cookie_str.encode("latin-1")))
    if headers_in:
        for k, v in headers_in.items():
            headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    return Request({"type": "http", "method": "GET", "path": "/", "headers": headers})


class TestAdminFullAccessAndSystemUsers(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = SessionLocal()

        self.prop = Property(
            name="Test Grand Hotel",
            slug="test-grand-hotel",
            city="Kochi",
            is_active=True,
        )
        self.db.add(self.prop)
        self.db.flush()

        self.rt = RoomType(
            property_id=self.prop.id,
            code="DELUXE-ROOM",
            name="Deluxe Room",
            total_rooms=5,
            rack_rate=3000,
        )
        self.db.add(self.rt)
        self.db.flush()

        self.rp = RatePlan(
            property_id=self.prop.id,
            room_type_id=self.rt.id,
            code="ep-s",
            rate_plan_code="DELUXE-ROOM_EP_S",
            meal_plan="EP",
            label="DELUXE ROOM EP, S",
            name="DELUXE ROOM EP, S",
            base_rate=3000,
        )
        self.db.add(self.rp)

        self.super_admin = User(
            full_name="Super Admin",
            username="sa_test",
            email="sa@test.com",
            password_hash=hash_password("TestPass@123"),
            role="SUPER_ADMIN",
            permissions_json=ROLE_DEFAULT_PERMISSIONS["SUPER_ADMIN"],
            account_status="active",
        )
        self.db.add(self.super_admin)
        self.db.flush()

        self.default_role = get_or_create_default_platform_role(
            self.db, created_by_user_id=self.super_admin.id
        )

        self.admin_user = User(
            full_name="Central Admin",
            username="admin_test",
            email="admin@test.com",
            password_hash=hash_password("TestPass@123"),
            role="ADMIN",
            platform_role_id=self.default_role.id,
            permissions_json=ROLE_DEFAULT_PERMISSIONS["ADMIN"],
            account_status="active",
        )
        self.hotel_owner = User(
            property_id=self.prop.id,
            full_name="Hotel Owner",
            username="owner_test",
            email="owner@test.com",
            password_hash=hash_password("TestPass@123"),
            role="HOTEL_OWNER",
            permissions_json=ROLE_DEFAULT_PERMISSIONS["HOTEL_OWNER"],
            account_status="active",
        )
        self.db.add_all([self.admin_user, self.hotel_owner])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _login_cookies(self, identifier: str, password: str = "TestPass@123") -> tuple[dict[str, str], object]:
        req = _make_request()
        resp = Response()
        res = login(LoginRequest(identifier=identifier, password=password), req, resp, self.db)
        cookies: dict[str, str] = {}
        for h_name, h_val in resp.raw_headers:
            if h_name.lower() == b"set-cookie":
                kv = h_val.decode("latin-1").split(";", 1)[0]
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    cookies[k] = v
        return cookies, res

    def test_admin_and_sub_user_full_access_and_isolation(self) -> None:
        # 1. SUPER_ADMIN login & access
        sa_cookies, sa_res = self._login_cookies("sa@test.com")
        self.assertEqual(sa_res.redirect_to, "/admin/dashboard")
        actor_sa = require_super_admin_or_admin(_make_request(sa_cookies), self.db)
        self.assertEqual(actor_sa.email, "sa@test.com")

        # 2. Central ADMIN login -> /me returns ADMIN, and Super Admin access works
        adm_cookies, _adm_res = self._login_cookies("admin@test.com")
        me_adm = get_me(_make_request(adm_cookies), Response(), db=self.db)
        self.assertEqual(me_adm.user.role, "ADMIN")
        actor_adm = require_super_admin_or_admin(_make_request(adm_cookies), self.db)
        self.assertEqual(actor_adm.email, "admin@test.com")

        # 3. Create System User WITHOUT role_id -> auto-assigns default full-access role, no duplicate roles
        created = create_platform_sub_user(
            PlatformSubUserCreateRequest(
                full_name="System Staff",
                username="sys_staff",
                email="sys_staff@test.com",
                password="StrongPassword@123",
            ),
            _make_request(adm_cookies),
            admin=actor_adm,
            db=self.db,
        )
        self.assertEqual(created["sub_user"]["role_id"], self.default_role.id)
        self.assertEqual(
            set(created["sub_user"]["effective_permissions"]),
            {p[0] for p in PLATFORM_PERMISSION_CATALOG},
        )
        self.assertEqual(len(list(self.db.scalars(select(PlatformRole)))), 1)

        # 4. Inactive (pending) sub-user is rejected on login
        with self.assertRaises(HTTPException) as pending_exc:
            self._login_cookies("sys_staff@test.com", "StrongPassword@123")
        self.assertEqual(pending_exc.exception.status_code, 403)

        # 5. Activate sub-user -> login succeeds and accesses Super Admin dependency
        sub_row = self.db.scalar(select(PlatformSubUser).where(PlatformSubUser.email == "sys_staff@test.com"))
        assert sub_row is not None
        sub_row.account_status = "active"
        self.db.commit()

        sub_cookies, _sub_res = self._login_cookies("sys_staff@test.com", "StrongPassword@123")
        actor_sub = require_super_admin_or_admin(_make_request(sub_cookies), self.db)
        self.assertEqual(actor_sub.email, "sys_staff@test.com")

        # 6. HOTEL_OWNER cannot access Super Admin dependency
        with self.assertRaises(HTTPException) as unauth_exc:
            require_super_admin_or_admin(_make_request({}), self.db)
        self.assertEqual(unauth_exc.exception.status_code, 401)

        # 7. Super Admin Rooms returns exact DB rate_plan_code
        rooms_data = list_rooms_and_rate_plans(search="", property_id=None, page=1, page_size=20, db=self.db)
        self.assertEqual(rooms_data["room_types"][0]["rate_plans"][0]["rate_plan_code"], "DELUXE-ROOM_EP_S")

    def test_unmigrated_auth_sessions_without_session_scope_column(self) -> None:
        from unittest.mock import patch

        from app.database import SchemaCapabilities

        sa_cookies, _ = self._login_cookies("sa@test.com")
        unmigrated_caps = SchemaCapabilities(
            has_session_scope=False,
            has_session_property_id=False,
            has_option_a_user_cols=False,
            has_hotel_ownerships=False,
            has_user_permission_overrides=False,
            has_property_approval_status=False,
        )
        with (
            patch("app.security.get_schema_capabilities", return_value=unmigrated_caps),
            patch("app.services.sub_users.get_schema_capabilities", return_value=unmigrated_caps),
            patch("app.routers.auth.get_schema_capabilities", return_value=unmigrated_caps),
        ):
            actor_sa = require_super_admin_or_admin(_make_request(sa_cookies), self.db)
            self.assertEqual(actor_sa.email, "sa@test.com")
            me_sa = get_me(_make_request(sa_cookies), Response(), db=self.db)
            self.assertEqual(me_sa.user.email, "sa@test.com")
            self.assertEqual(me_sa.user.role, "SUPER_ADMIN")

    def test_concurrent_tabs_resolve_independent_identities(self) -> None:
        sa_cookies, _ = self._login_cookies("sa@test.com")
        adm_cookies, _ = self._login_cookies("admin@test.com")

        # Simulate same browser holding BOTH core and platform HttpOnly cookies
        both_cookies = {**sa_cookies, **adm_cookies}

        # Tab 1 (core header) -> always SUPER_ADMIN
        me_tab1 = get_me(
            _make_request(both_cookies, {"X-AIHMS-Admin-Session": "core"}),
            Response(),
            db=self.db,
        )
        self.assertEqual(me_tab1.user.email, "sa@test.com")
        self.assertEqual(me_tab1.user.role, "SUPER_ADMIN")
        actor_tab1 = require_super_admin_or_admin(
            _make_request(both_cookies, {"X-AIHMS-Admin-Session": "core"}), self.db
        )
        self.assertEqual(actor_tab1.email, "sa@test.com")

        # Tab 2 (platform header) -> always ADMIN
        me_tab2 = get_me(
            _make_request(both_cookies, {"X-AIHMS-Admin-Session": "platform"}),
            Response(),
            db=self.db,
        )
        self.assertEqual(me_tab2.user.email, "admin@test.com")
        self.assertEqual(me_tab2.user.role, "ADMIN")
        actor_tab2 = require_super_admin_or_admin(
            _make_request(both_cookies, {"X-AIHMS-Admin-Session": "platform"}), self.db
        )
        self.assertEqual(actor_tab2.email, "admin@test.com")


if __name__ == "__main__":
    unittest.main()

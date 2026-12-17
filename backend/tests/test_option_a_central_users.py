"""Comprehensive regression tests for Option A Central Users Consolidation."""

import sys
from pathlib import Path
import unittest

from fastapi import HTTPException, Response
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import Base
from app.models import (
    AuthSession,
    HotelOwnership,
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
    UserPermissionOverride,
)
from app.routers.auth import get_me, hotel_owner_login, hotel_owner_reset_password_with_old, login, logout
from app.routers.hotel_admin import _resolve_owner_property, owner_list_properties
from app.routers.super_admin import get_dashboard
from app.schemas import HotelOwnerResetPasswordRequest, LoginRequest
from app.security import (
    HOTEL_OWNER_SESSION_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    get_current_session,
    hash_password,
    normalize_role,
    resolve_hotel_context,
    verify_password,
)
from app.services.sub_users import (
    HOTEL_STAFF_SESSION_COOKIE_NAME,
    PLATFORM_SESSION_COOKIE_NAME,
    get_current_hotel_staff_context,
    get_current_platform_context,
    get_strict_hotel_owner_property,
)


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        headers.append((b"cookie", cookie_str.encode("latin-1")))
    return Request({"type": "http", "path": "/", "headers": headers, "scheme": "http", "client": ("127.0.0.1", 12345)})


def _extract_cookies(response: Response) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in response.raw_headers:
        if k.lower() == b"set-cookie":
            raw = v.decode("latin-1").split(";", 1)[0]
            if "=" in raw:
                name, val = raw.split("=", 1)
                out[name.strip()] = val.strip()
    return out


class TestOptionACentralUsers(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.SessionLocal()

        # Properties (never using 101 or DEMO)
        self.prop_a = Property(id=201, name="Option A Resort One", slug="option-a-one", city="Kochi")
        self.prop_b = Property(id=202, name="Option A Resort Two", slug="option-a-two", city="Munnar")
        self.prop_c = Property(id=203, name="Other Owner Hotel", slug="other-hotel", city="Goa")
        self.db.add_all([self.prop_a, self.prop_b, self.prop_c])
        self.db.flush()

        # Super Admin
        self.sa = User(
            full_name="Central Super Admin",
            username="central_sa",
            email="central_sa@example.com",
            password_hash=hash_password("SuperPass@123"),
            role="SUPER_ADMIN",
            legacy_role="super_admin",
            legacy_source_table="users",
            account_status="active",
        )
        self.db.add(self.sa)
        self.db.flush()

        # Platform Role + Permissions for ADMIN
        p_view = PlatformPermission(code="hotels.view", module="hotels", action="view", label="View Hotels")
        p_edit = PlatformPermission(code="hotels.edit", module="hotels", action="edit", label="Edit Hotels")
        self.db.add_all([p_view, p_edit])
        self.db.flush()
        self.plat_role = PlatformRole(
            name="Ops Analyst",
            slug="ops-analyst",
            is_active=True,
            created_by_user_id=self.sa.id,
        )
        self.db.add(self.plat_role)
        self.db.flush()
        self.db.add(PlatformRolePermission(role_id=self.plat_role.id, permission_id=p_view.id))

        # Central ADMIN user (migrated from platform_sub_users) with grant override
        self.admin_user = User(
            full_name="Central Admin",
            username="central_admin",
            email="central_admin@example.com",
            password_hash=hash_password("AdminPass@123"),
            role="ADMIN",
            legacy_role="platform_sub_user",
            legacy_source_table="platform_sub_users",
            legacy_source_id=901,
            platform_role_id=self.plat_role.id,
            created_by_user_id=self.sa.id,
            account_status="active",
        )
        self.db.add(self.admin_user)
        self.db.flush()
        self.db.add(
            UserPermissionOverride(
                user_id=self.admin_user.id,
                system_scope="platform",
                permission_code="hotels.edit",
                effect="grant",
            )
        )

        # Multi-hotel HOTEL_OWNER owning prop_a and prop_b (NOT prop_c)
        self.owner = User(
            property_id=self.prop_a.id,
            full_name="Multi Hotel Owner",
            username="multi_owner",
            email="multi_owner@example.com",
            password_hash=hash_password("OwnerPass@123"),
            role="HOTEL_OWNER",
            legacy_role="hotel_owner",
            legacy_source_table="users",
            account_status="active",
        )
        self.db.add(self.owner)
        self.db.flush()
        self.db.add_all([
            HotelOwnership(user_id=self.owner.id, property_id=self.prop_a.id, is_primary=True, status="active"),
            HotelOwnership(user_id=self.owner.id, property_id=self.prop_b.id, is_primary=False, status="active"),
        ])

        # HOTEL_ADMIN_USER scoped to prop_a
        self.hotel_admin = User(
            property_id=self.prop_a.id,
            full_name="Hotel Admin User",
            username="hotel_admin_201",
            email="hotel_admin_201@example.com",
            password_hash=hash_password("HAdminPass@123"),
            role="HOTEL_ADMIN_USER",
            legacy_role="hotel_admin",
            legacy_source_table="users",
            account_status="active",
        )
        self.db.add(self.hotel_admin)

        # Hotel Role + Central HOTEL_USER scoped to prop_a
        h_rooms = HotelPermission(code="rooms.view", module="rooms", action="view", label="Rooms View")
        h_rates = HotelPermission(code="rates.view", module="rates", action="view", label="Rates View")
        self.db.add_all([h_rooms, h_rates])
        self.db.flush()
        self.hotel_role = HotelRole(
            property_id=self.prop_a.id,
            name="Front Desk",
            slug="front-desk",
            is_active=True,
            created_by_user_id=self.owner.id,
        )
        self.db.add(self.hotel_role)
        self.db.flush()
        self.db.add(HotelRolePermission(role_id=self.hotel_role.id, permission_id=h_rooms.id))
        self.db.add(HotelRolePermission(role_id=self.hotel_role.id, permission_id=h_rates.id))

        self.hotel_user = User(
            property_id=self.prop_a.id,
            full_name="Hotel Staff User",
            username="hotel_staff_201",
            email="hotel_staff_201@example.com",
            password_hash=hash_password("StaffPass@123"),
            role="HOTEL_USER",
            legacy_role="hotel_sub_user",
            legacy_source_table="hotel_sub_users",
            legacy_source_id=902,
            hotel_role_id=self.hotel_role.id,
            created_by_user_id=self.owner.id,
            account_status="active",
        )
        self.db.add(self.hotel_user)
        self.db.flush()
        self.db.add(
            UserPermissionOverride(
                user_id=self.hotel_user.id,
                system_scope="hotel",
                permission_code="rates.view",
                effect="revoke",
            )
        )

        # Unassigned migrated staff (needs_property_assignment=True)
        self.unassigned_staff = User(
            property_id=None,
            full_name="Unassigned Staff",
            username="unassigned_staff",
            email="unassigned@example.com",
            password_hash=hash_password("StaffPass@123"),
            role="HOTEL_USER",
            legacy_role="staff",
            legacy_source_table="users",
            needs_property_assignment=True,
            account_status="active",
        )
        self.db.add(self.unassigned_staff)
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_five_role_mappings_and_password_hash_preservation(self):
        self.assertEqual(normalize_role("super_admin"), "SUPER_ADMIN")
        self.assertEqual(normalize_role("ADMIN"), "ADMIN")
        self.assertEqual(normalize_role("hotel_owner"), "HOTEL_OWNER")
        self.assertEqual(normalize_role("hotel_admin"), "HOTEL_ADMIN_USER")
        self.assertEqual(normalize_role("staff"), "HOTEL_USER")
        self.assertTrue(verify_password("StaffPass@123", self.hotel_user.password_hash))

    def test_login_page_allowlists_and_session_isolation(self):
        # Login Page 1 allows SUPER_ADMIN and ADMIN
        r_sa = Response()
        res_sa = login(LoginRequest(identifier="CENTRAL_SA", password="SuperPass@123"), _make_request(), r_sa, self.db)
        self.assertEqual(res_sa.account_type, "SUPER_ADMIN")
        self.assertIn(SESSION_COOKIE_NAME, _extract_cookies(r_sa))

        r_admin = Response()
        res_admin = login(LoginRequest(identifier="central_admin@example.com", password="AdminPass@123"), _make_request(), r_admin, self.db)
        self.assertEqual(res_admin.account_type, "platform_sub_user")
        admin_cookies = _extract_cookies(r_admin)
        self.assertIn(PLATFORM_SESSION_COOKIE_NAME, admin_cookies)
        self.assertNotIn(SESSION_COOKIE_NAME, admin_cookies)

        # Verify ADMIN permissions include role + grant override
        plat_req = _make_request({PLATFORM_SESSION_COOKIE_NAME: admin_cookies[PLATFORM_SESSION_COOKIE_NAME]})
        _, _, _, admin_perms = get_current_platform_context(plat_req, self.db)
        self.assertEqual(admin_perms, ["hotels.edit", "hotels.view"])

        # ADMIN session cannot authenticate core Super Admin session
        with self.assertRaises(HTTPException) as ctx_core:
            get_current_session(plat_req, self.db)
        self.assertEqual(ctx_core.exception.status_code, 401)

        # Login Page 1 rejects all hotel roles generically (401)
        for ident, pw in [
            ("multi_owner", "OwnerPass@123"),
            ("hotel_admin_201", "HAdminPass@123"),
            ("hotel_staff_201", "StaffPass@123"),
        ]:
            with self.assertRaises(HTTPException) as ctx:
                login(LoginRequest(identifier=ident, password=pw), _make_request(), Response(), self.db)
            self.assertEqual(ctx.exception.status_code, 401)

        # Login Page 2 rejects SUPER_ADMIN and ADMIN generically (401)
        for ident, pw in [("central_sa", "SuperPass@123"), ("central_admin", "AdminPass@123")]:
            with self.assertRaises(HTTPException) as ctx:
                hotel_owner_login(LoginRequest(identifier=ident, password=pw), _make_request(), Response(), self.db)
            self.assertEqual(ctx.exception.status_code, 401)

    def test_multi_hotel_owner_and_property_isolation(self):
        r_own = Response()
        res_own = hotel_owner_login(LoginRequest(identifier="multi_owner", password="OwnerPass@123"), _make_request(), r_own, self.db)
        self.assertEqual(res_own.account_type, "HOTEL_OWNER")
        self.assertEqual(len(res_own.user.owned_properties), 2)
        own_cookies = _extract_cookies(r_own)
        req_own = _make_request({HOTEL_OWNER_SESSION_COOKIE_NAME: own_cookies[HOTEL_OWNER_SESSION_COOKIE_NAME]})
        sess_ctx = get_current_session(req_own, self.db)

        listed = owner_list_properties(req_own, session_ctx=sess_ctx, db=self.db)
        self.assertEqual([p["property_id"] for p in listed["properties"]], [201, 202])

        # Owner can switch between 201 and 202, blocked from 203
        self.assertEqual(_resolve_owner_property(req_own, 202, sess_ctx, self.db)[1].id, 202)
        with self.assertRaises(HTTPException) as ctx_203:
            _resolve_owner_property(req_own, 203, sess_ctx, self.db)
        self.assertEqual(ctx_203.exception.status_code, 403)

        # HOTEL_ADMIN_USER scoped strictly to 201
        r_ha = Response()
        res_ha = hotel_owner_login(LoginRequest(identifier="hotel_admin_201", password="HAdminPass@123"), _make_request(), r_ha, self.db)
        self.assertEqual(res_ha.account_type, "HOTEL_ADMIN_USER")
        ha_sess = get_current_session(_make_request({HOTEL_OWNER_SESSION_COOKIE_NAME: _extract_cookies(r_ha)[HOTEL_OWNER_SESSION_COOKIE_NAME]}), self.db)
        with self.assertRaises(HTTPException) as ctx_ha_202:
            resolve_hotel_context(self.db, ha_sess[0], ha_sess[1], requested_property_id=202)
        self.assertEqual(ctx_ha_202.exception.status_code, 403)

        # HOTEL_OWNER can access hotel staff management for owned properties (201, 202), blocked on 203
        u_own, p_201 = get_strict_hotel_owner_property(property_id=201, session_ctx=sess_ctx, db=self.db)
        self.assertEqual(u_own.id, self.owner.id)
        self.assertEqual(p_201.id, 201)
        _, p_202 = get_strict_hotel_owner_property(property_id=202, session_ctx=sess_ctx, db=self.db)
        self.assertEqual(p_202.id, 202)
        with self.assertRaises(HTTPException) as ctx_staff_203:
            get_strict_hotel_owner_property(property_id=203, session_ctx=sess_ctx, db=self.db)
        self.assertEqual(ctx_staff_203.exception.status_code, 403)
        # Non-HOTEL_OWNER roles (e.g. HOTEL_ADMIN_USER) blocked from staff management
        with self.assertRaises(HTTPException) as ctx_staff_ha:
            get_strict_hotel_owner_property(property_id=201, session_ctx=ha_sess, db=self.db)
        self.assertEqual(ctx_staff_ha.exception.status_code, 403)

    def test_hotel_user_permissions_unassigned_blocking_and_must_change_password(self):
        r_hs = Response()
        res_hs = hotel_owner_login(LoginRequest(identifier="hotel_staff_201", password="StaffPass@123"), _make_request(), r_hs, self.db)
        self.assertEqual(res_hs.account_type, "hotel_sub_user")
        hs_cookies = _extract_cookies(r_hs)
        self.assertIn(HOTEL_STAFF_SESSION_COOKIE_NAME, hs_cookies)
        hs_req = _make_request({HOTEL_STAFF_SESSION_COOKIE_NAME: hs_cookies[HOTEL_STAFF_SESSION_COOKIE_NAME]})
        _, _, prop, _, perms = get_current_hotel_staff_context(hs_req, self.db)
        self.assertEqual(prop.id, 201)
        # rates.view was revoked via UserPermissionOverride
        self.assertEqual(perms, ["rooms.view"])

        # Unassigned staff blocked from login and hotel context
        with self.assertRaises(HTTPException) as ctx_unassigned:
            hotel_owner_login(LoginRequest(identifier="unassigned_staff", password="StaffPass@123"), _make_request(), Response(), self.db)
        self.assertEqual(ctx_unassigned.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_ctx:
            resolve_hotel_context(self.db, self.unassigned_staff, AuthSession(id=0, jti="x", user_id=self.unassigned_staff.id))
        self.assertEqual(ctx_ctx.exception.status_code, 403)

        # Even when must_change_password=True, owner logs in directly to /hotel/dashboard without forced reset
        self.owner.must_change_password = True
        self.db.commit()
        r_own = Response()
        res_force = hotel_owner_login(LoginRequest(identifier="multi_owner", password="OwnerPass@123"), _make_request(), r_own, self.db)
        self.assertEqual(res_force.redirect_to, "/hotel/dashboard")
        req_own = _make_request({HOTEL_OWNER_SESSION_COOKIE_NAME: _extract_cookies(r_own)[HOTEL_OWNER_SESSION_COOKIE_NAME]})
        resolved_user, _resolved_prop = _resolve_owner_property(
            req_own, None, get_current_session(req_own, self.db), self.db
        )
        self.assertEqual(resolved_user.id, self.owner.id)

    def test_total_users_kpi_avoids_double_counting(self):
        # Add legacy source rows matching legacy_source_id=901 and 902 (already migrated into users)
        self.db.add(
            PlatformSubUser(
                id=901,
                role_id=self.plat_role.id,
                created_by_user_id=self.sa.id,
                full_name="Central Admin",
                username="central_admin",
                email="central_admin@example.com",
                password_hash=self.admin_user.password_hash,
                account_status="active",
            )
        )
        self.db.add(
            HotelSubUser(
                id=902,
                property_id=self.prop_a.id,
                role_id=self.hotel_role.id,
                created_by_user_id=self.owner.id,
                full_name="Hotel Staff User",
                username="hotel_staff_201",
                email="hotel_staff_201@example.com",
                password_hash=self.hotel_user.password_hash,
                account_status="active",
            )
        )
        self.db.commit()

        kpi = get_dashboard(property_id=None, db=self.db)
        # Exactly 6 central User rows in setUp, NOT 8
        self.assertEqual(kpi["summary"]["total_users"], 6)
        self.assertEqual(kpi["summary"]["platform_sub_users"], 0)
        self.assertEqual(kpi["summary"]["hotel_sub_users"], 0)


class TestUnmigratedProductionSchemaCompat(unittest.TestCase):
    """Verify Option A code runs safely against the exact unmigrated production schema."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        with self.engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE properties (
                    property_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL DEFAULT 1,
                    property_code VARCHAR(30) NOT NULL DEFAULT '',
                    name VARCHAR(150) NOT NULL,
                    slug VARCHAR(180) NOT NULL DEFAULT '',
                    property_type VARCHAR(30) NOT NULL DEFAULT 'hotel',
                    star_rating INTEGER NULL,
                    description TEXT NULL,
                    address_line1 VARCHAR(255) NOT NULL DEFAULT '',
                    city VARCHAR(100) NOT NULL DEFAULT '',
                    state VARCHAR(100) NOT NULL DEFAULT '',
                    postal_code VARCHAR(20) NOT NULL DEFAULT '',
                    latitude NUMERIC NULL,
                    longitude NUMERIC NULL,
                    check_in_time VARCHAR(20) NOT NULL DEFAULT '14:00:00',
                    check_out_time VARCHAR(20) NOT NULL DEFAULT '11:00:00',
                    total_rooms INTEGER NOT NULL DEFAULT 1,
                    security_deposit_amount NUMERIC NOT NULL DEFAULT 50000,
                    deposit_status VARCHAR(20) NOT NULL DEFAULT 'pending',
                    commission_percent NUMERIC NOT NULL DEFAULT 4.5,
                    is_published BOOLEAN NOT NULL DEFAULT 0,
                    external_hotel_id VARCHAR(100) NULL,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    user_initial VARCHAR(2) NULL,
                    category VARCHAR(60) NOT NULL DEFAULT 'Hotel',
                    onboarding_status VARCHAR(20) NOT NULL DEFAULT 'completed',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            conn.execute(text("""
                CREATE TABLE users (
                    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    property_id INTEGER NULL,
                    full_name VARCHAR(120) NOT NULL,
                    username VARCHAR(80) NOT NULL UNIQUE,
                    email VARCHAR(160) NOT NULL UNIQUE,
                    phone_number VARCHAR(40) NOT NULL DEFAULT '',
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(30) NOT NULL DEFAULT 'staff',
                    permissions_json TEXT NULL,
                    account_status VARCHAR(30) NOT NULL DEFAULT 'pending',
                    must_change_password BOOLEAN NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            conn.execute(text("""
                CREATE TABLE auth_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    jti VARCHAR(64) NOT NULL UNIQUE,
                    user_id INTEGER NOT NULL,
                    expires_at DATETIME NOT NULL,
                    revoked_at DATETIME NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            for ddl in [
                """CREATE TABLE platform_permissions (id INTEGER PRIMARY KEY AUTOINCREMENT, code VARCHAR(80) NOT NULL UNIQUE, module VARCHAR(40) NOT NULL, action VARCHAR(40) NOT NULL, label VARCHAR(120) NOT NULL, description VARCHAR(255) NOT NULL DEFAULT '')""",
                """CREATE TABLE platform_roles (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR(80) NOT NULL, slug VARCHAR(80) NOT NULL UNIQUE, description VARCHAR(255) NOT NULL DEFAULT '', is_active BOOLEAN NOT NULL DEFAULT 1, created_by_user_id INTEGER NOT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
                """CREATE TABLE platform_role_permissions (id INTEGER PRIMARY KEY AUTOINCREMENT, role_id INTEGER NOT NULL, permission_id INTEGER NOT NULL)""",
                """CREATE TABLE platform_sub_users (id INTEGER PRIMARY KEY AUTOINCREMENT, role_id INTEGER NOT NULL, created_by_user_id INTEGER NOT NULL, full_name VARCHAR(120) NOT NULL, username VARCHAR(80) NOT NULL UNIQUE, email VARCHAR(160) NOT NULL UNIQUE, phone_number VARCHAR(40) NOT NULL DEFAULT '', password_hash VARCHAR(255) NOT NULL, account_status VARCHAR(30) NOT NULL DEFAULT 'pending', last_login_at DATETIME NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
                """CREATE TABLE platform_user_permissions (id INTEGER PRIMARY KEY AUTOINCREMENT, sub_user_id INTEGER NOT NULL, permission_id INTEGER NOT NULL, effect VARCHAR(10) NOT NULL)""",
                """CREATE TABLE platform_auth_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, jti VARCHAR(64) NOT NULL UNIQUE, sub_user_id INTEGER NOT NULL, expires_at DATETIME NOT NULL, revoked_at DATETIME NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
                """CREATE TABLE hotel_permissions (id INTEGER PRIMARY KEY AUTOINCREMENT, code VARCHAR(80) NOT NULL UNIQUE, module VARCHAR(40) NOT NULL, action VARCHAR(40) NOT NULL, label VARCHAR(120) NOT NULL, description VARCHAR(255) NOT NULL DEFAULT '')""",
                """CREATE TABLE hotel_roles (id INTEGER PRIMARY KEY AUTOINCREMENT, property_id INTEGER NOT NULL, name VARCHAR(80) NOT NULL, slug VARCHAR(80) NOT NULL, description VARCHAR(255) NOT NULL DEFAULT '', is_active BOOLEAN NOT NULL DEFAULT 1, created_by_user_id INTEGER NOT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
                """CREATE TABLE hotel_role_permissions (id INTEGER PRIMARY KEY AUTOINCREMENT, role_id INTEGER NOT NULL, permission_id INTEGER NOT NULL)""",
                """CREATE TABLE hotel_sub_users (id INTEGER PRIMARY KEY AUTOINCREMENT, property_id INTEGER NOT NULL, role_id INTEGER NOT NULL, created_by_user_id INTEGER NOT NULL, full_name VARCHAR(120) NOT NULL, username VARCHAR(80) NOT NULL UNIQUE, email VARCHAR(160) NOT NULL UNIQUE, phone_number VARCHAR(40) NOT NULL DEFAULT '', password_hash VARCHAR(255) NOT NULL, account_status VARCHAR(30) NOT NULL DEFAULT 'pending', last_login_at DATETIME NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
                """CREATE TABLE hotel_user_permissions (id INTEGER PRIMARY KEY AUTOINCREMENT, sub_user_id INTEGER NOT NULL, permission_id INTEGER NOT NULL, effect VARCHAR(10) NOT NULL)""",
                """CREATE TABLE hotel_auth_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, jti VARCHAR(64) NOT NULL UNIQUE, sub_user_id INTEGER NOT NULL, property_id INTEGER NOT NULL, expires_at DATETIME NOT NULL, revoked_at DATETIME NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
                """CREATE TABLE sub_user_audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, system_scope VARCHAR(20) NOT NULL, property_id INTEGER NULL, actor_type VARCHAR(30) NOT NULL, actor_id INTEGER NOT NULL, actor_identifier VARCHAR(160) NOT NULL DEFAULT '', action VARCHAR(80) NOT NULL, target_type VARCHAR(40) NOT NULL DEFAULT '', target_id INTEGER NULL, details_json TEXT NOT NULL DEFAULT '{}', ip_address VARCHAR(64) NOT NULL DEFAULT '', created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
            ]:
                conn.execute(text(ddl))

            from app.models import Booking, DailyInventory, RatePlan, RatePublishLog, RoomType

            Base.metadata.create_all(
                conn,
                tables=[
                    RoomType.__table__,
                    RatePlan.__table__,
                    DailyInventory.__table__,
                    RatePublishLog.__table__,
                    Booking.__table__,
                ],
            )
            conn.execute(text("INSERT INTO properties (property_id, owner_id, name, slug, city) VALUES (301, 2, 'Unmigrated Hotel', 'unmigrated-hotel', 'Chennai'), (302, 99, 'Other Hotel', 'other-hotel', 'Madurai')"))
            sa_hash = hash_password("SuperPass@123")
            own_hash = hash_password("OwnerPass@123")
            conn.execute(
                text(
                    "INSERT INTO users (user_id, property_id, full_name, username, email, password_hash, role, account_status, must_change_password) VALUES "
                    "(1, NULL, 'SA', 'sa_unmig', 'sa_unmig@example.com', :sa_h, 'super_admin', 'active', 0), "
                    "(2, 301, 'Owner', 'owner_unmig', 'owner_unmig@example.com', :own_h, 'hotel_owner', 'active', 0), "
                    "(3, NULL, 'Legacy Admin', 'legacy_admin', 'legacy_admin@example.com', :own_h, 'admin', 'active', 0), "
                    "(4, NULL, 'Legacy Guest', 'legacy_guest', 'legacy_guest@example.com', :own_h, 'guest', 'active', 0)"
                ),
                {"sa_h": sa_hash, "own_h": own_hash},
            )

        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.SessionLocal()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_unmigrated_super_admin_login_dashboard_me_and_logout(self):
        resp = Response()
        res = login(LoginRequest(identifier="sa_unmig", password="SuperPass@123"), _make_request(), resp, self.db)
        self.assertEqual(res.account_type, "SUPER_ADMIN")
        cookies = _extract_cookies(resp)
        self.assertIn(SESSION_COOKIE_NAME, cookies)

        req = _make_request({SESSION_COOKIE_NAME: cookies[SESSION_COOKIE_NAME]})
        sess_ctx = get_current_session(req, self.db)
        me = get_me(req, Response(), session_ctx=sess_ctx, db=self.db)
        self.assertEqual(me.user.role, "SUPER_ADMIN")

        kpi = get_dashboard(property_id=None, db=self.db)
        self.assertEqual(kpi["summary"]["total_users"], 4)

        logout(req, Response(), db=self.db)
        with self.assertRaises(HTTPException) as ctx_revoked:
            get_current_session(req, self.db)
        self.assertEqual(ctx_revoked.exception.status_code, 401)

    def test_unmigrated_hotel_owner_login_property_isolation_and_password_change(self):
        resp = Response()
        res = hotel_owner_login(LoginRequest(identifier="owner_unmig@example.com", password="OwnerPass@123"), _make_request(), resp, self.db)
        self.assertEqual(res.account_type, "HOTEL_OWNER")
        cookies = _extract_cookies(resp)
        req = _make_request({HOTEL_OWNER_SESSION_COOKIE_NAME: cookies[HOTEL_OWNER_SESSION_COOKIE_NAME]})
        sess_ctx = get_current_session(req, self.db)

        listed = owner_list_properties(req, session_ctx=sess_ctx, db=self.db)
        self.assertEqual([p["property_id"] for p in listed["properties"]], [301])
        self.assertEqual(_resolve_owner_property(req, 301, sess_ctx, self.db)[1].id, 301)

        with self.assertRaises(HTTPException) as ctx_302:
            _resolve_owner_property(req, 302, sess_ctx, self.db)
        self.assertEqual(ctx_302.exception.status_code, 403)

        hotel_owner_reset_password_with_old(
            HotelOwnerResetPasswordRequest(
                identifier="owner_unmig",
                current_password="OwnerPass@123",
                new_password="NewOwner@2026",
                confirm_new_password="NewOwner@2026",
            ),
            _make_request(),
            self.db,
        )
        with self.assertRaises(HTTPException) as ctx_revoked:
            get_current_session(req, self.db)
        self.assertEqual(ctx_revoked.exception.status_code, 401)

    def test_unresolved_legacy_roles_not_mapped_and_rejected_on_both_portals(self):
        self.assertEqual(normalize_role("admin"), "admin")
        self.assertEqual(normalize_role("guest"), "guest")
        for ident in ("legacy_admin", "legacy_guest"):
            with self.assertRaises(HTTPException) as ctx1:
                login(LoginRequest(identifier=ident, password="OwnerPass@123"), _make_request(), Response(), self.db)
            self.assertEqual(ctx1.exception.status_code, 401)
            with self.assertRaises(HTTPException) as ctx2:
                hotel_owner_login(LoginRequest(identifier=ident, password="OwnerPass@123"), _make_request(), Response(), self.db)
            self.assertEqual(ctx2.exception.status_code, 401)


class TestGlobalOptionalPasswordChangeAllFiveRoles(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db: Session = SessionLocal()

        self.prop = Property(id=101, name="Cape Vista", city="Kanyakumari", is_active=True, onboarding_status="completed")
        self.db.add(self.prop)
        self.db.flush()

        self.plat_role = PlatformRole(name="Ops", slug="ops", is_active=True, created_by_user_id=1)
        self.hotel_role = HotelRole(property_id=101, name="Manager", slug="manager", is_active=True, created_by_user_id=1)
        self.db.add_all([self.plat_role, self.hotel_role])
        self.db.flush()

        self.users = {
            "SUPER_ADMIN": User(
                full_name="SA",
                username="sa_opt",
                email="sa_opt@example.com",
                password_hash=hash_password("Pass@1234"),
                role="SUPER_ADMIN",
                account_status="active",
                must_change_password=True,
            ),
            "ADMIN": User(
                full_name="Plat",
                username="plat_opt",
                email="plat_opt@example.com",
                password_hash=hash_password("Pass@1234"),
                role="ADMIN",
                platform_role_id=self.plat_role.id,
                account_status="active",
                must_change_password=True,
            ),
            "HOTEL_OWNER": User(
                property_id=101,
                full_name="Owner",
                username="owner_opt",
                email="owner_opt@example.com",
                password_hash=hash_password("Pass@1234"),
                role="HOTEL_OWNER",
                account_status="active",
                must_change_password=True,
            ),
            "HOTEL_ADMIN_USER": User(
                property_id=101,
                full_name="Hotel Admin",
                username="hadm_opt",
                email="hadm_opt@example.com",
                password_hash=hash_password("Pass@1234"),
                role="HOTEL_ADMIN_USER",
                account_status="active",
                must_change_password=True,
            ),
            "HOTEL_USER": User(
                property_id=101,
                full_name="Staff",
                username="staff_opt",
                email="staff_opt@example.com",
                password_hash=hash_password("Pass@1234"),
                role="HOTEL_USER",
                hotel_role_id=self.hotel_role.id,
                account_status="active",
                must_change_password=True,
            ),
        }
        self.db.add_all(self.users.values())
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_all_five_roles_login_directly_even_with_must_change_password_and_optional_reset(self) -> None:
        # 1. SUPER_ADMIN & ADMIN log in through /api/auth/login -> respective dashboards
        for role_name, expected_redirect in (("SUPER_ADMIN", "/admin/dashboard"), ("ADMIN", "/platform/dashboard")):
            u = self.users[role_name]
            resp = Response()
            res = login(LoginRequest(identifier=u.username, password="Pass@1234"), _make_request(), resp, self.db)
            self.assertEqual(res.redirect_to, expected_redirect)

        # 2. HOTEL_OWNER, HOTEL_ADMIN_USER, HOTEL_USER log in through /api/auth/hotel-owner/login -> respective dashboards
        for role_name, expected_redirect in (
            ("HOTEL_OWNER", "/hotel/dashboard"),
            ("HOTEL_ADMIN_USER", "/hotel/dashboard"),
            ("HOTEL_USER", "/hotel/staff/dashboard"),
        ):
            u = self.users[role_name]
            resp = Response()
            res = hotel_owner_login(LoginRequest(identifier=u.username, password="Pass@1234"), _make_request(), resp, self.db)
            self.assertEqual(res.redirect_to, expected_redirect)

        # 3. Suspended account still rejected
        self.users["HOTEL_OWNER"].account_status = "suspended"
        self.db.commit()
        with self.assertRaises(HTTPException) as ctx_susp:
            hotel_owner_login(LoginRequest(identifier="owner_opt", password="Pass@1234"), _make_request(), Response(), self.db)
        self.assertEqual(ctx_susp.exception.status_code, 403)
        self.users["HOTEL_OWNER"].account_status = "active"
        self.db.commit()

        # 4. Optional password reset works and updates subsequent login
        hotel_owner_reset_password_with_old(
            HotelOwnerResetPasswordRequest(
                identifier="owner_opt",
                current_password="Pass@1234",
                new_password="NewOwnerPass@2026",
                confirm_new_password="NewOwnerPass@2026",
            ),
            _make_request(),
            self.db,
        )
        with self.assertRaises(HTTPException) as ctx_old:
            hotel_owner_login(LoginRequest(identifier="owner_opt", password="Pass@1234"), _make_request(), Response(), self.db)
        self.assertEqual(ctx_old.exception.status_code, 401)

        res_new = hotel_owner_login(
            LoginRequest(identifier="owner_opt", password="NewOwnerPass@2026"),
            _make_request(),
            Response(),
            self.db,
        )
        self.assertEqual(res_new.redirect_to, "/hotel/dashboard")


if __name__ == "__main__":
    unittest.main()

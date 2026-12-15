"""Comprehensive security, RBAC, and isolation tests for Dual Sub-User Management."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException, Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import (
    AuthSession,
    HotelAuthSession,
    PlatformAuthSession,
    Property,
    RoomType,
    SubUserAuditLog,
    User,
)
from app.routers.hotel_staff_auth import HotelStaffLoginRequest, hotel_staff_login, hotel_staff_logout
from app.routers.hotel_staff_management import (
    HotelRoleCreateRequest,
    HotelSubUserCreateRequest,
    HotelSubUserUpdateRequest,
    create_hotel_role,
    create_hotel_staff,
    delete_hotel_role,
    update_hotel_staff,
)
from app.routers.hotel_staff_portal import staff_dashboard
from app.routers.platform_auth import PlatformLoginRequest, platform_login, platform_logout
from app.routers.platform_portal import platform_dashboard, platform_list_hotels
from app.routers.platform_sub_users import (
    PlatformRoleCreateRequest,
    PlatformSubUserCreateRequest,
    PlatformSubUserUpdateRequest,
    create_platform_role,
    create_platform_sub_user,
    delete_platform_role,
    update_platform_sub_user,
)
from app.security import create_access_session, hash_password
from app.services.sub_users import (
    HOTEL_STAFF_SESSION_COOKIE_NAME,
    PLATFORM_SESSION_COOKIE_NAME,
    decode_and_validate_hotel_staff_session,
    decode_and_validate_platform_session,
    get_strict_hotel_owner_property,
    require_hotel_staff_permission,
    require_platform_permission,
)


def _make_req(cookies=None, headers=None):
    return SimpleNamespace(
        cookies=cookies or {},
        headers=headers or {},
        url=SimpleNamespace(scheme="http"),
        client=SimpleNamespace(host="127.0.0.1"),
    )


def _setup_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS ota_channels (channel_id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)"
        )
        conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS reservations (
                reservation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_reference TEXT, property_id INTEGER NOT NULL, channel_id INTEGER,
                guest_name TEXT, guest_email TEXT, guest_phone TEXT,
                check_in_date TEXT, check_out_date TEXT, nights INTEGER,
                total_adults INTEGER, total_children INTEGER,
                gross_total_amount REAL, ota_commission_amount REAL, net_property_revenue REAL,
                payment_mode TEXT, payment_status TEXT, booking_status TEXT, created_at TEXT
            )
            """
        )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class TestDualSubUserManagement(unittest.TestCase):
    def setUp(self):
        self.SessionLocal = _setup_db()
        with self.SessionLocal() as db:
            self.sa = User(
                username="sa_dual",
                email="sa_dual@example.com",
                password_hash=hash_password("Pass1234!"),
                full_name="Super Admin",
                role="super_admin",
                account_status="active",
            )
            self.owner1 = User(
                username="owner1_dual",
                email="owner1_dual@example.com",
                password_hash=hash_password("Pass1234!"),
                full_name="Owner One",
                role="hotel_owner",
                account_status="active",
            )
            self.owner2 = User(
                username="owner2_dual",
                email="owner2_dual@example.com",
                password_hash=hash_password("Pass1234!"),
                full_name="Owner Two",
                role="hotel_owner",
                account_status="active",
            )
            db.add_all([self.sa, self.owner1, self.owner2])
            db.flush()

            self.prop1 = Property(
                name="Hotel Alpha",
                property_code="HA1",
                slug="hotel-alpha",
                city="Kochi",
                state="KL",
                property_type="Hotel",
                category="Hotel",
                owner_id=self.owner1.id,
                is_active=True,
                onboarding_status="completed",
            )
            self.prop2 = Property(
                name="Hotel Beta",
                property_code="HB2",
                slug="hotel-beta",
                city="Goa",
                state="GA",
                property_type="Hotel",
                category="Hotel",
                owner_id=self.owner2.id,
                is_active=True,
                onboarding_status="completed",
            )
            db.add_all([self.prop1, self.prop2])
            db.flush()
            db.add(RoomType(property_id=self.prop1.id, code="STD", name="Standard", total_rooms=5, total_inventory=5))
            db.add(RoomType(property_id=self.prop2.id, code="DLX", name="Deluxe", total_rooms=8, total_inventory=8))
            db.commit()

            self.sa_id = self.sa.id
            self.owner1_id = self.owner1.id
            self.owner2_id = self.owner2.id
            self.prop1_id = self.prop1.id
            self.prop2_id = self.prop2.id

    def test_system_a_platform_lifecycle_pending_activation_overrides_and_revocation(self):
        with self.SessionLocal() as db:
            sa = db.get(User, self.sa_id)
            req = _make_req()

            # 1. Create custom role
            role_res = create_platform_role(
                PlatformRoleCreateRequest(
                    name="Support Viewer",
                    description="Read hotels only",
                    permission_codes=["hotels.view"],
                ),
                request=req,
                admin=sa,
                db=db,
            )
            role_id = role_res["role"]["id"]

            # 2. Invalid permission code rejected (privilege escalation / unknown perm)
            with self.assertRaises(HTTPException) as ctx_bad_perm:
                create_platform_role(
                    PlatformRoleCreateRequest(name="Bad", permission_codes=["super_admin.all"]),
                    request=req,
                    admin=sa,
                    db=db,
                )
            self.assertEqual(ctx_bad_perm.exception.status_code, 422)

            # 3. Create Platform Sub-User -> defaults to pending
            sub_res = create_platform_sub_user(
                PlatformSubUserCreateRequest(
                    full_name="Emp One",
                    username="emp1",
                    email="emp1@company.com",
                    password="StrongPass1!",
                    role_id=role_id,
                ),
                request=req,
                admin=sa,
                db=db,
            )
            sub_id = sub_res["sub_user"]["id"]
            self.assertEqual(sub_res["sub_user"]["account_status"], "pending")

            # 4. Cannot delete role while sub-user is assigned
            with self.assertRaises(HTTPException) as ctx_del:
                delete_platform_role(role_id=role_id, request=req, admin=sa, db=db)
            self.assertEqual(ctx_del.exception.status_code, 409)

            # 5. Pending account cannot log in
            with self.assertRaises(HTTPException) as ctx_pending:
                platform_login(
                    PlatformLoginRequest(identifier="emp1", password="StrongPass1!"),
                    request=req,
                    response=Response(),
                    db=db,
                )
            self.assertEqual(ctx_pending.exception.status_code, 403)

            # 6. Activate sub-user
            update_platform_sub_user(
                sub_id,
                PlatformSubUserUpdateRequest(account_status="active"),
                request=req,
                admin=sa,
                db=db,
            )

            # 7. Invalid password rejected
            with self.assertRaises(HTTPException) as ctx_bad_pw:
                platform_login(
                    PlatformLoginRequest(identifier="emp1", password="WrongPassword1!"),
                    request=req,
                    response=Response(),
                    db=db,
                )
            self.assertEqual(ctx_bad_pw.exception.status_code, 401)

            # 8. Valid login issues cookie & session
            resp = Response()
            login_res = platform_login(
                PlatformLoginRequest(identifier="emp1@company.com", password="StrongPass1!"),
                request=req,
                response=resp,
                db=db,
            )
            self.assertEqual(login_res["user"]["permissions"], ["hotels.view"])
            sess_row = db.scalar(select(PlatformAuthSession).where(PlatformAuthSession.sub_user_id == sub_id))
            self.assertIsNotNone(sess_row)
            cookie_hdr = resp.headers.get("set-cookie", "")
            self.assertIn(PLATFORM_SESSION_COOKIE_NAME, cookie_hdr)

            # Extract raw JWT from set-cookie header
            token = cookie_hdr.split(f"{PLATFORM_SESSION_COOKIE_NAME}=")[1].split(";")[0]

            # 9. Cross-system rejection: Platform token rejected by Hotel Staff validator
            with self.assertRaises(HTTPException) as ctx_cross:
                decode_and_validate_hotel_staff_session(token, db)
            self.assertEqual(ctx_cross.exception.status_code, 401)

            # 10. Authorized hotels.view works; unauthorized dashboard.view fails with 403
            sub_u, r_obj, _s, perms = decode_and_validate_platform_session(token, db)
            hotels_out = platform_list_hotels(
                search="",
                status_filter="all",
                page=1,
                page_size=20,
                _ctx=(sub_u, r_obj, perms),
                db=db,
            )
            self.assertGreaterEqual(hotels_out["total"], 2)
            with self.assertRaises(HTTPException) as ctx_no_dash:
                require_platform_permission("dashboard.view")((sub_u, r_obj, _s, perms))
            self.assertEqual(ctx_no_dash.exception.status_code, 403)

            # 11. Individual grant takes immediate effect on next request
            update_platform_sub_user(
                sub_id,
                PlatformSubUserUpdateRequest(grants=["dashboard.view"], revokes=["hotels.view"]),
                request=req,
                admin=sa,
                db=db,
            )
            sub_u2, r_obj2, _s2, perms2 = decode_and_validate_platform_session(token, db)
            self.assertEqual(perms2, ["dashboard.view"])
            dash_out = platform_dashboard(property_id=None, _ctx=(sub_u2, r_obj2, perms2), db=db)
            self.assertIn("kpis", dash_out)

            # 12. Deactivation immediately revokes active sessions
            update_platform_sub_user(
                sub_id,
                PlatformSubUserUpdateRequest(account_status="inactive"),
                request=req,
                admin=sa,
                db=db,
            )
            with self.assertRaises(HTTPException) as ctx_revoked:
                decode_and_validate_platform_session(token, db)
            self.assertEqual(ctx_revoked.exception.status_code, 401)

            # 13. Audit logs recorded
            audit_cnt = len(list(db.scalars(select(SubUserAuditLog).where(SubUserAuditLog.system_scope == "platform"))))
            self.assertGreaterEqual(audit_cnt, 5)

    def test_system_b_hotel_staff_isolation_owner_only_and_cross_property_rejection(self):
        with self.SessionLocal() as db:
            sa = db.get(User, self.sa_id)
            owner1 = db.get(User, self.owner1_id)
            owner2 = db.get(User, self.owner2_id)
            prop1 = db.get(Property, self.prop1_id)
            prop2 = db.get(Property, self.prop2_id)
            req = _make_req()

            # 1. Super Admin (even in Hotel Access Mode) cannot manage hotel staff -> 403
            sa_token, _ = create_access_session(db, sa)
            sa_sess = db.scalar(select(AuthSession).where(AuthSession.user_id == sa.id))
            with self.assertRaises(HTTPException) as ctx_sa:
                get_strict_hotel_owner_property(property_id=prop1.id, session_ctx=(sa, sa_sess), db=db)
            self.assertEqual(ctx_sa.exception.status_code, 403)

            # 2. Owner 1 creates custom role and staff member for Property 1
            r1 = create_hotel_role(
                HotelRoleCreateRequest(name="Front Desk", permission_codes=["dashboard.view", "rooms.view"]),
                request=req,
                ctx=(owner1, prop1),
                db=db,
            )
            role1_id = r1["role"]["id"]

            # Owner 2 cannot assign Owner 1's role_id to Property 2 staff
            with self.assertRaises(HTTPException) as ctx_cross_role:
                create_hotel_staff(
                    HotelSubUserCreateRequest(
                        full_name="Bad Staff",
                        username="badstaff",
                        email="bad@beta.com",
                        password="StrongPass1!",
                        role_id=role1_id,
                    ),
                    request=req,
                    ctx=(owner2, prop2),
                    db=db,
                )
            self.assertEqual(ctx_cross_role.exception.status_code, 404)

            s1 = create_hotel_staff(
                HotelSubUserCreateRequest(
                    full_name="Alpha Staff",
                    username="alphastaff",
                    email="staff@alpha.com",
                    password="StrongPass1!",
                    role_id=role1_id,
                ),
                request=req,
                ctx=(owner1, prop1),
                db=db,
            )
            staff_id = s1["staff"]["id"]
            self.assertEqual(s1["staff"]["account_status"], "pending")

            # Activate staff
            update_hotel_staff(
                staff_id,
                HotelSubUserUpdateRequest(account_status="active"),
                request=req,
                ctx=(owner1, prop1),
                db=db,
            )

            # Login as Hotel Staff
            resp = Response()
            hotel_staff_login(
                HotelStaffLoginRequest(identifier="alphastaff", password="StrongPass1!"),
                request=req,
                response=resp,
                db=db,
            )
            token = resp.headers["set-cookie"].split(f"{HOTEL_STAFF_SESSION_COOKIE_NAME}=")[1].split(";")[0]

            # Cross-system rejection: Hotel Staff token rejected by Platform validator
            with self.assertRaises(HTTPException) as ctx_plat:
                decode_and_validate_platform_session(token, db)
            self.assertEqual(ctx_plat.exception.status_code, 401)

            # Own property dashboard succeeds
            su, hr, hp, _hs, hperms = decode_and_validate_hotel_staff_session(token, db)
            dash = staff_dashboard(property_id=None, ctx=(su, hr, hp, hperms), db=db)
            self.assertEqual(dash["property"]["id"], prop1.id)

            # Forged cross-property property_id rejected with 403
            with self.assertRaises(HTTPException) as ctx_forged:
                staff_dashboard(property_id=prop2.id, ctx=(su, hr, hp, hperms), db=db)
            self.assertEqual(ctx_forged.exception.status_code, 403)

            # Missing permission rejected with 403
            with self.assertRaises(HTTPException) as ctx_perm:
                require_hotel_staff_permission("rates.publish")((su, hr, hp, _hs, hperms))
            self.assertEqual(ctx_perm.exception.status_code, 403)

            # Logout revokes session
            hotel_staff_logout(
                request=_make_req(cookies={HOTEL_STAFF_SESSION_COOKIE_NAME: token}),
                response=Response(),
                db=db,
            )
            with self.assertRaises(HTTPException) as ctx_logged_out:
                decode_and_validate_hotel_staff_session(token, db)
            self.assertEqual(ctx_logged_out.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()

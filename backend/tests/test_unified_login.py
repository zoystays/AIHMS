import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException, Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app.database import Base
from app.models import (
    AuthSession,
    HotelRole,
    HotelSubUser,
    PlatformRole,
    PlatformSubUser,
    Property,
    SuperAdminUser,
    User,
)
from app.routers.auth import login
from app.schemas import LoginRequest
from app.security import hash_password


def _make_request(ip: str = "127.0.0.1") -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/auth/login",
        "headers": [],
        "client": (ip, 12345),
        "scheme": "http",
        "server": ("testserver", 80),
        "query_string": b"",
    }
    return Request(scope)


def _cookie_names(response: Response) -> set[str]:
    names = set()
    for k, v in response.raw_headers:
        if k.lower() == b"set-cookie":
            cookie_str = v.decode("latin-1")
            names.add(cookie_str.split("=", 1)[0].strip())
    return names


class UnifiedLoginTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autocommit=False, autoflush=False)

        db = self.SessionLocal()
        try:
            prop = Property(
                name="Test Hotel",
                city="Chennai",
                slug="test-hotel",
                is_active=True,
            )
            db.add(prop)
            db.flush()
            self.prop_id = prop.id

            hrole = HotelRole(
                property_id=prop.id,
                name="Front Desk",
                slug="front-desk",
                is_active=True,
                created_by_user_id=1,
            )
            db.add(hrole)
            db.flush()
            self.hrole_id = hrole.id
            db.commit()
        finally:
            db.close()

    def tearDown(self):
        self.engine.dispose()

    def _call_login(self, identifier: str, password: str):
        db = self.SessionLocal()
        resp = Response()
        try:
            res = login(
                payload=LoginRequest(identifier=identifier, password=password),
                request=_make_request(),
                response=resp,
                db=db,
            )
            return res, _cookie_names(resp)
        finally:
            db.close()

    def test_single_hotel_owner_login(self):
        db = self.SessionLocal()
        db.add(
            User(
                full_name="Owner One",
                username="owner1",
                email="owner1@example.com",
                password_hash=hash_password("Secret123!"),
                role="HOTEL_OWNER",
                property_id=self.prop_id,
                account_status="active",
            )
        )
        db.commit()
        db.close()

        body, cookies = self._call_login("owner1@example.com", "Secret123!")
        self.assertEqual(body.account_type, "HOTEL_OWNER")
        self.assertEqual(body.redirect_to, "/property/dashboard")
        self.assertIn("aihms_hotel_session", cookies)

    def test_single_hotel_staff_login(self):
        db = self.SessionLocal()
        db.add(
            HotelSubUser(
                property_id=self.prop_id,
                role_id=self.hrole_id,
                full_name="Staff One",
                username="staff1",
                email="staff1@example.com",
                password_hash=hash_password("Secret123!"),
                account_status="active",
                created_by_user_id=1,
            )
        )
        db.commit()
        db.close()

        body, cookies = self._call_login("staff1@example.com", "Secret123!")
        self.assertEqual(body.account_type, "hotel_sub_user")
        self.assertEqual(body.redirect_to, "/property/staff/dashboard")
        self.assertEqual(body.hotel_staff_user["property_id"], self.prop_id)
        self.assertEqual(body.hotel_staff_user["role"]["slug"], "front-desk")
        self.assertIn("aihms_hotel_staff_session", cookies)

    def test_single_hotel_admin_user_login(self):
        db = self.SessionLocal()
        admin_role = HotelRole(
            property_id=self.prop_id,
            name="Hotel Admin",
            slug="hotel-admin",
            is_active=True,
            created_by_user_id=1,
        )
        db.add(admin_role)
        db.flush()
        db.add(
            HotelSubUser(
                property_id=self.prop_id,
                role_id=admin_role.id,
                full_name="Hotel Admin User",
                username="hoteladmin1",
                email="hoteladmin1@example.com",
                password_hash=hash_password("Secret123!"),
                account_status="active",
                created_by_user_id=1,
            )
        )
        db.commit()
        db.close()

        body, cookies = self._call_login("hoteladmin1@example.com", "Secret123!")
        self.assertEqual(body.account_type, "hotel_sub_user")
        self.assertEqual(body.redirect_to, "/property/staff/dashboard")
        self.assertEqual(body.hotel_staff_user["property_id"], self.prop_id)
        self.assertEqual(body.hotel_staff_user["role"]["slug"], "hotel-admin")
        self.assertIn("aihms_hotel_staff_session", cookies)

    def test_single_super_admin_user_login(self):
        db = self.SessionLocal()
        db.add(
            SuperAdminUser(
                name="Sys Admin",
                username="sysadmin1",
                email="sysadmin1@example.com",
                password_hash=hash_password("Secret123!"),
                role="ADMIN",
                status="active",
            )
        )
        db.commit()
        db.close()

        body, cookies = self._call_login("sysadmin1@example.com", "Secret123!")
        self.assertEqual(body.account_type, "SUPER_ADMIN")
        self.assertEqual(body.user.role, "ADMIN")
        self.assertEqual(body.redirect_to, "/admin/dashboard")
        self.assertIn("aihms_session", cookies)

    def test_duplicate_users_and_super_admin_users_returns_409_without_session(self):
        db = self.SessionLocal()
        db.add(
            User(
                full_name="Dup User",
                username="dup1",
                email="dup1@example.com",
                password_hash=hash_password("Secret123!"),
                role="HOTEL_OWNER",
                property_id=self.prop_id,
                account_status="active",
            )
        )
        db.add(
            SuperAdminUser(
                name="Dup SA",
                username="dup1",
                email="dup1@example.com",
                password_hash=hash_password("Secret123!"),
                role="ADMIN",
                status="active",
            )
        )
        db.commit()
        db.close()

        with self.assertRaises(HTTPException) as ctx:
            self._call_login("dup1@example.com", "Secret123!")
        self.assertEqual(ctx.exception.status_code, 409)
        db = self.SessionLocal()
        self.assertEqual(len(list(db.scalars(select(AuthSession)))), 0)
        db.close()

    def test_duplicate_users_and_hotel_sub_users_returns_409_without_session(self):
        db = self.SessionLocal()
        db.add(
            User(
                full_name="Dup Owner",
                username="dup2",
                email="dup2@example.com",
                password_hash=hash_password("Secret123!"),
                role="HOTEL_OWNER",
                property_id=self.prop_id,
                account_status="active",
            )
        )
        db.add(
            HotelSubUser(
                property_id=self.prop_id,
                role_id=self.hrole_id,
                full_name="Dup Staff",
                username="dup2",
                email="dup2@example.com",
                password_hash=hash_password("Secret123!"),
                account_status="active",
                created_by_user_id=1,
            )
        )
        db.commit()
        db.close()

        with self.assertRaises(HTTPException) as ctx:
            self._call_login("dup2@example.com", "Secret123!")
        self.assertEqual(ctx.exception.status_code, 409)
        db = self.SessionLocal()
        self.assertEqual(len(list(db.scalars(select(AuthSession)))), 0)
        db.close()

    def test_wrong_password_returns_401(self):
        with self.assertRaises(HTTPException) as ctx:
            self._call_login("nobody@example.com", "Wrong!")
        self.assertEqual(ctx.exception.status_code, 401)

    def test_inactive_hotel_sub_user_returns_403(self):
        db = self.SessionLocal()
        db.add(
            HotelSubUser(
                property_id=self.prop_id,
                role_id=self.hrole_id,
                full_name="Inactive Staff",
                username="inactstaff",
                email="inactstaff@example.com",
                password_hash=hash_password("Secret123!"),
                account_status="inactive",
                created_by_user_id=1,
            )
        )
        db.commit()
        db.close()

        with self.assertRaises(HTTPException) as ctx:
            self._call_login("inactstaff@example.com", "Secret123!")
        self.assertEqual(ctx.exception.status_code, 403)

    def test_inactive_user_returns_403(self):
        db = self.SessionLocal()
        db.add(
            User(
                full_name="Inactive Owner",
                username="inactowner",
                email="inactowner@example.com",
                password_hash=hash_password("Secret123!"),
                role="HOTEL_OWNER",
                property_id=self.prop_id,
                account_status="inactive",
            )
        )
        db.commit()
        db.close()

        with self.assertRaises(HTTPException) as ctx:
            self._call_login("inactowner@example.com", "Secret123!")
        self.assertEqual(ctx.exception.status_code, 403)

    def test_legacy_platform_sub_user_login(self):
        db = self.SessionLocal()
        prole = PlatformRole(
            name="Platform Support",
            slug="platform-support",
            is_active=True,
            created_by_user_id=1,
        )
        db.add(prole)
        db.flush()
        db.add(
            PlatformSubUser(
                role_id=prole.id,
                full_name="Legacy Admin",
                username="legacyadmin",
                email="legacyadmin@example.com",
                password_hash=hash_password("Secret123!"),
                account_status="active",
                created_by_user_id=1,
            )
        )
        db.commit()
        db.close()

        body, cookies = self._call_login("legacyadmin@example.com", "Secret123!")
        self.assertEqual(body.account_type, "platform_sub_user")
        self.assertEqual(body.redirect_to, "/platform/dashboard")
        self.assertIn("aihms_platform_session", cookies)

    def test_admin_does_not_inherit_super_admin_permissions(self):
        db = self.SessionLocal()
        db.add(
            SuperAdminUser(
                name="Scoped Admin",
                username="scopedadmin",
                email="scopedadmin@example.com",
                password_hash=hash_password("Secret123!"),
                role="ADMIN",
                status="active",
                permissions_json='["hotels.view"]',
            )
        )
        db.commit()
        db.close()

        body, _cookies = self._call_login("scopedadmin@example.com", "Secret123!")
        self.assertEqual(body.user.role, "ADMIN")
        self.assertEqual(body.user.permissions, ["hotels.view"])
        self.assertNotIn("system_users.manage", body.user.permissions)


if __name__ == "__main__":
    unittest.main()

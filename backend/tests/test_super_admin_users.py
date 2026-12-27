import sys
from pathlib import Path
from types import SimpleNamespace
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import Base
from app.models import SuperAdminUser
from app.security import hash_password
from app.services.super_admin_users_service import (
    authenticate_super_admin_user,
    create_super_admin_admin_user,
    resolve_super_admin_creator_id,
    resolve_super_admin_session_user,
)


class TestSuperAdminUsersService(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        with self.SessionLocal() as db:
            sa = SuperAdminUser(
                legacy_user_id=5,
                name="Super Admin",
                email="admin@admin.com",
                username="abi313551",
                password_hash=hash_password("SuperPass123!"),
                role="SUPER_ADMIN",
                status="active",
            )
            dup_admin = SuperAdminUser(
                legacy_user_id=None,
                name="CHITHAMBARESH",
                email="admin@admin.com",
                username="admin",
                password_hash=hash_password("AdminPass456!"),
                role="ADMIN",
                status="active",
            )
            db.add_all([sa, dup_admin])
            db.commit()

    def test_duplicate_email_distinguished_by_password_and_session_resolution(self):
        with self.SessionLocal() as db:
            u_sa = authenticate_super_admin_user(db, identifier="admin@admin.com", password="SuperPass123!")
            self.assertIsNotNone(u_sa)
            self.assertEqual(u_sa.role, "SUPER_ADMIN")

            u_adm = authenticate_super_admin_user(db, identifier="admin@admin.com", password="AdminPass456!")
            self.assertIsNotNone(u_adm)
            self.assertEqual(u_adm.role, "ADMIN")

            created = create_super_admin_admin_user(
                db,
                payload={
                    "full_name": "New Admin",
                    "email": "newadmin@test.com",
                    "username": "newadmin",
                    "password": "NewAdmin789!",
                },
            )
            self.assertEqual(created["role"], "ADMIN")

            sess = SimpleNamespace(user_source="super_admin_users", user_id=created["id"])
            resolved = resolve_super_admin_session_user(db, sess)
            self.assertIsNotNone(resolved)
            self.assertEqual(resolved.username, "newadmin")
            self.assertIsNone(resolved.legacy_user_id)

    def test_creator_id_resolution_for_migrated_and_new_super_admin_users(self):
        with self.SessionLocal() as db:
            # Migrated core Super Admin: legacy users.user_id=5 maps to super_admin_users.id=1
            legacy_sa = SimpleNamespace(id=5)
            creator_id = resolve_super_admin_creator_id(db, legacy_sa)
            self.assertEqual(creator_id, 1)

            created_by_legacy = create_super_admin_admin_user(
                db,
                payload={
                    "full_name": "Created By Legacy SA",
                    "email": "created1@test.com",
                    "username": "created1",
                    "designation": "Manager",
                    "password": "StrongPass123!",
                },
                created_by_id=creator_id,
            )
            self.assertEqual(created_by_legacy["role"], "ADMIN")
            row1 = db.get(SuperAdminUser, created_by_legacy["id"])
            self.assertEqual(row1.created_by, 1)

            # New SuperAdminUser: uses its own super_admin_users.id directly
            new_sa = db.get(SuperAdminUser, 2)
            self.assertIsNotNone(new_sa)
            creator_id_new = resolve_super_admin_creator_id(db, new_sa)
            self.assertEqual(creator_id_new, 2)

            created_by_new = create_super_admin_admin_user(
                db,
                payload={
                    "full_name": "Created By New Admin",
                    "email": "created2@test.com",
                    "username": "created2",
                    "designation": "Supervisor",
                    "password": "StrongPass456!",
                },
                created_by_id=creator_id_new,
            )
            self.assertEqual(created_by_new["role"], "ADMIN")
            row2 = db.get(SuperAdminUser, created_by_new["id"])
            self.assertEqual(row2.created_by, 2)

    def test_create_central_platform_session_pair_for_super_admin_users(self):
        from app.models import AuthSession
        from app.services.sub_users import create_central_platform_session_pair

        with self.SessionLocal() as db:
            sa_super = db.get(SuperAdminUser, 1)
            sa_admin = db.get(SuperAdminUser, 2)
            at1, _, rt1, _ = create_central_platform_session_pair(db, sa_super)
            at2, _, rt2, _ = create_central_platform_session_pair(db, sa_admin)
            self.assertTrue(at1 and rt1 and at2 and rt2)
            sessions = db.query(AuthSession).all()
            self.assertEqual(len(sessions), 2)

            from app.security import decode_and_validate_session, rotate_auth_session_refresh
            resolved_user, resolved_sess = decode_and_validate_session(at2, db)
            self.assertEqual(resolved_user.id, 2)
            self.assertEqual(resolved_sess.session_scope, "core")
            rot_res = rotate_auth_session_refresh(db, rt2, expected_scope="core")
            new_at = next(x for x in rot_res if isinstance(x, str))
            self.assertTrue(new_at)
            refreshed_user, refreshed_sess = decode_and_validate_session(new_at, db)
            self.assertEqual(refreshed_user.id, 2)
            self.assertEqual(refreshed_user.role, "ADMIN")
            self.assertEqual(refreshed_sess.user_source, "super_admin_users")
            self.assertEqual(refreshed_sess.super_admin_user_id, 2)

    def test_serialize_user_for_super_admin_user(self):
        from app.routers.auth import _serialize_user

        with self.SessionLocal() as db:
            sa_admin = db.get(SuperAdminUser, 2)
            out = _serialize_user(sa_admin, db=db)
            self.assertEqual(out.id, 2)
            self.assertIsNone(out.property_id)
            self.assertEqual(out.full_name, "CHITHAMBARESH")
            self.assertEqual(out.role, "ADMIN")

    def test_permissions_create_update_and_list_reload(self):
        from app.services.super_admin_users_service import list_super_admin_users, update_super_admin_user

        with self.SessionLocal() as db:
            created = create_super_admin_admin_user(
                db,
                payload={
                    "full_name": "Perm Admin",
                    "email": "permadmin@test.com",
                    "username": "permadmin",
                    "password": "StrongPass123!",
                    "grants": ["hotels.view", "invalid.code.ignored"],
                },
            )
            self.assertEqual(created["grants"], ["hotels.view"])
            self.assertEqual(created["effective_permissions"], ["hotels.view"])

            updated = update_super_admin_user(
                db,
                user_id=created["id"],
                payload={"grants": ["hotels.view", "reservations.view"]},
            )
            self.assertEqual(updated["grants"], ["hotels.view", "reservations.view"])

            users = list_super_admin_users(db)
            reloaded = next(u for u in users if u["id"] == created["id"])
            self.assertEqual(reloaded["effective_permissions"], ["hotels.view", "reservations.view"])

            cleared = update_super_admin_user(db, user_id=created["id"], payload={"grants": []})
            self.assertEqual(cleared["grants"], [])

    def test_super_admin_permission_enforcement(self):
        from fastapi import HTTPException
        from app.security import get_effective_permissions, require_super_admin_permission

        with self.SessionLocal() as db:
            sa_super = db.get(SuperAdminUser, 1)
            sa_admin = db.get(SuperAdminUser, 2)
            sa_admin.permissions_json = '["hotels.view", "bookings.view"]'
            db.commit()

            self.assertEqual(get_effective_permissions(sa_admin), ["hotels.view", "bookings.view"])
            dep_allow = require_super_admin_permission("hotels.view")
            self.assertEqual(dep_allow(user=sa_admin).id, 2)

            dep_deny = require_super_admin_permission("hotels.approve")
            with self.assertRaises(HTTPException) as ctx:
                dep_deny(user=sa_admin)
            self.assertEqual(ctx.exception.status_code, 403)
            self.assertEqual(dep_deny(user=sa_super).id, 1)

    def test_require_super_admin_or_admin_allows_admin_and_super_admin(self):
        from fastapi import HTTPException
        from starlette.requests import Request
        from app.security import SESSION_COOKIE_NAME, create_session_pair
        from app.services.sub_users import require_super_admin_or_admin

        with self.SessionLocal() as db:
            sa_admin = db.get(SuperAdminUser, 2)
            token, *_ = create_session_pair(db, sa_admin, session_scope="core")
            req = Request({"type": "http", "headers": [(b"cookie", f"{SESSION_COOKIE_NAME}={token}".encode())]})
            resolved = require_super_admin_or_admin(req, db)
            self.assertEqual(resolved.id, 2)
            self.assertEqual(resolved.role, "ADMIN")

            sa_admin.status = "inactive"
            db.commit()
            with self.assertRaises(HTTPException) as ctx:
                require_super_admin_or_admin(req, db)
            self.assertIn(ctx.exception.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()

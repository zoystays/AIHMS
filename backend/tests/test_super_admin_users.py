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


if __name__ == "__main__":
    unittest.main()

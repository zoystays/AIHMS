import os
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import Base
from app.models import OtaCredential, Property, RatePlan, RoomType, User
from app.routers.hotel_admin import (
    create_ota_credential_endpoint,
    get_ota_credentials_endpoint,
    save_ota_rate_plan_mappings_endpoint,
    save_ota_room_mappings_endpoint,
    update_ota_credential_endpoint,
)


class TestOtaManagement(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", future=True)
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        with self.SessionLocal() as db:
            self.owner1 = User(full_name="Owner 1", username="owner1", email="o1@test.com", password_hash="x", role="HOTEL_OWNER")
            self.super_admin = User(full_name="Super Admin", username="sa", email="sa@test.com", password_hash="x", role="SUPER_ADMIN")
            self.admin_user = User(full_name="Admin User", username="adm", email="adm@test.com", password_hash="x", role="ADMIN")
            self.hotel_admin = User(full_name="Hotel Admin", username="ha", email="ha@test.com", password_hash="x", role="HOTEL_ADMIN_USER")
            self.hotel_staff = User(full_name="Hotel Staff", username="hs", email="hs@test.com", password_hash="x", role="HOTEL_USER")
            db.add_all([self.owner1, self.super_admin, self.admin_user, self.hotel_admin, self.hotel_staff])
            db.flush()

            self.prop1 = Property(name="Prop 1", slug="prop-1", city="TestCity", owner_id=self.owner1.id, is_active=True)
            self.prop2 = Property(name="Prop 2", slug="prop-2", city="TestCity", owner_id=self.owner1.id, is_active=True)
            db.add_all([self.prop1, self.prop2])
            db.flush()

            self.rt1 = RoomType(property_id=self.prop1.id, name="Deluxe", code="deluxe", total_rooms=5, max_guests=2)
            self.rt2 = RoomType(property_id=self.prop2.id, name="Suite", code="suite", total_rooms=3, max_guests=2)
            db.add_all([self.rt1, self.rt2])
            db.flush()

            self.rp1 = RatePlan(room_type_id=self.rt1.id, name="EP", code="DELUXE_EP_S", meal_plan="EP", base_rate=2000)
            self.rp2 = RatePlan(room_type_id=self.rt2.id, name="CP", code="SUITE_CP_S", meal_plan="CP", base_rate=4000)
            db.add_all([self.rp1, self.rp2])
            db.commit()

            self.owner1_id = self.owner1.id
            self.sa_id = self.super_admin.id
            self.adm_id = self.admin_user.id
            self.ha_id = self.hotel_admin.id
            self.hs_id = self.hotel_staff.id
            self.prop1_id = self.prop1.id
            self.prop2_id = self.prop2.id
            self.rt1_id = self.rt1.id
            self.rt2_id = self.rt2.id
            self.rp1_id = self.rp1.id
            self.rp2_id = self.rp2.id

    def test_strict_hotel_owner_only_access_and_encryption(self):
        test_key = Fernet.generate_key().decode("utf-8")
        with patch.dict(os.environ, {"OTA_ENCRYPTION_KEY": test_key}):
            with self.SessionLocal() as db:
                owner1 = db.get(User, self.owner1_id)
                prop1 = db.get(Property, self.prop1_id)

                created = create_ota_credential_endpoint(
                    payload={
                        "channel_name": "Booking.com",
                        "hotel_id_code": "BKG-101",
                        "username": "hotel_user",
                        "password": "SuperSecretPassword123!",
                        "portal_url": "https://admin.booking.com",
                    },
                    ctx=(owner1, prop1),
                    db=db,
                )
                self.assertEqual(created["password"], "SuperSecretPassword123!")

                # Verify encrypted at rest in DB
                raw_row = db.get(OtaCredential, created["id"])
                self.assertNotEqual(raw_row.password_encrypted, "SuperSecretPassword123!")

                listed = get_ota_credentials_endpoint(ctx=(owner1, prop1), db=db)
                self.assertEqual(len(listed["credentials"]), 1)
                self.assertEqual(listed["credentials"][0]["password"], "SuperSecretPassword123!")

                updated = update_ota_credential_endpoint(
                    credential_id=created["id"],
                    payload={"password": "NewPassword456!"},
                    ctx=(owner1, prop1),
                    db=db,
                )
                self.assertEqual(updated["password"], "NewPassword456!")

                # Non-HOTEL_OWNER roles must all be rejected with 403
                for uid in (self.sa_id, self.adm_id, self.ha_id, self.hs_id):
                    u = db.get(User, uid)
                    with self.assertRaises(HTTPException) as exc:
                        get_ota_credentials_endpoint(ctx=(u, prop1), db=db)
                    self.assertEqual(exc.exception.status_code, 403)

    def test_ota_encryption_key_missing_and_invalid_rejected(self):
        from app.services.ota_service import encrypt_ota_password

        with patch.dict(os.environ, {"OTA_ENCRYPTION_KEY": ""}):
            with self.assertRaises(HTTPException) as exc_missing:
                encrypt_ota_password("secret")
            self.assertEqual(exc_missing.exception.status_code, 500)
            self.assertIn("not configured", exc_missing.exception.detail)

        with patch.dict(os.environ, {"OTA_ENCRYPTION_KEY": "not-a-valid-fernet-key"}):
            with self.assertRaises(HTTPException) as exc_invalid:
                encrypt_ota_password("secret")
            self.assertEqual(exc_invalid.exception.status_code, 500)
            self.assertIn("invalid", exc_invalid.exception.detail)

    def test_mappings_and_cross_property_isolation(self):
        with self.SessionLocal() as db:
            owner1 = db.get(User, self.owner1_id)
            prop1 = db.get(Property, self.prop1_id)

            rm_res = save_ota_room_mappings_endpoint(
                payload={
                    "mappings": [
                        {
                            "room_type_id": self.rt1_id,
                            "channel_name": "Booking.com",
                            "ota_room_id": "OTA-RM-1",
                            "ota_room_name": "Deluxe King",
                        }
                    ]
                },
                ctx=(owner1, prop1),
                db=db,
            )
            self.assertEqual(len(rm_res["mappings"]), 1)
            self.assertEqual(rm_res["mappings"][0]["ota_room_id"], "OTA-RM-1")

            # Cross-property room_type_id must be rejected
            with self.assertRaises(HTTPException) as exc_rm:
                save_ota_room_mappings_endpoint(
                    payload={"mappings": [{"room_type_id": self.rt2_id, "channel_name": "Booking.com", "ota_room_id": "X"}]},
                    ctx=(owner1, prop1),
                    db=db,
                )
            self.assertEqual(exc_rm.exception.status_code, 403)

            rp_res = save_ota_rate_plan_mappings_endpoint(
                payload={
                    "mappings": [
                        {
                            "rate_plan_id": self.rp1_id,
                            "channel_name": "Booking.com",
                            "ota_rate_plan_id": "OTA-RP-1",
                            "ota_rate_plan_name": "Standard Rate",
                        }
                    ]
                },
                ctx=(owner1, prop1),
                db=db,
            )
            self.assertEqual(len(rp_res["mappings"]), 1)

            # Cross-property rate_plan_id must be rejected
            with self.assertRaises(HTTPException) as exc_rp:
                save_ota_rate_plan_mappings_endpoint(
                    payload={"mappings": [{"rate_plan_id": self.rp2_id, "channel_name": "Booking.com", "ota_rate_plan_id": "X"}]},
                    ctx=(owner1, prop1),
                    db=db,
                )
            self.assertEqual(exc_rp.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

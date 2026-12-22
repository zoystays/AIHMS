"""Tests for Hotel Owner Booking Engine CMS, media upload/delete, property isolation, and public integration."""

import base64
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import AuthSession, Property, RatePlan, RoomType, User
from app.routers.booking_engine import get_public_hotel_by_slug
from app.routers.hotel_admin import (
    _resolve_owner_property,
    owner_delete_booking_engine_media,
    owner_get_booking_engine_settings,
    owner_update_booking_engine_settings,
    owner_upload_booking_engine_media,
)
from app.security import ROLE_DEFAULT_PERMISSIONS, SESSION_COOKIE_NAME, create_access_session, hash_password
from app.services.booking_engine_cms import resolve_property_media_path


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items() if v)
        if cookie_str:
            headers.append((b"cookie", cookie_str.encode("latin-1")))
    return Request({"type": "http", "method": "GET", "path": "/", "headers": headers})


class TestBookingEngineCms(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = SessionLocal()

        self.prop_a = Property(name="Seafront A", slug="seafront-a", city="Kochi", is_active=True)
        self.prop_b = Property(name="Hilltop B", slug="hilltop-b", city="Munnar", is_active=True)
        self.db.add_all([self.prop_a, self.prop_b])
        self.db.flush()

        self.rt_a = RoomType(
            property_id=self.prop_a.id,
            code="DLX-A",
            name="Deluxe Sea View",
            total_rooms=5,
            max_guests=3,
            rack_rate=4000,
        )
        self.rt_b = RoomType(
            property_id=self.prop_b.id,
            code="STE-B",
            name="Hill Suite",
            total_rooms=3,
            max_guests=2,
            rack_rate=6000,
        )
        self.db.add_all([self.rt_a, self.rt_b])
        self.db.flush()

        self.rp_a = RatePlan(
            property_id=self.prop_a.id,
            room_type_id=self.rt_a.id,
            code="ep-dbl",
            rate_plan_code="DLX-A_EP_DBL",
            meal_plan="EP",
            label="DLX-A EP, DBL",
            name="DLX-A EP, DBL",
            base_rate=4000,
        )
        self.db.add(self.rp_a)

        self.owner_a = User(
            property_id=self.prop_a.id,
            full_name="Owner A",
            username="owner_cms_a",
            email="owner_cms_a@test.com",
            password_hash=hash_password("TestPass@123"),
            role="HOTEL_OWNER",
            permissions_json=ROLE_DEFAULT_PERMISSIONS["HOTEL_OWNER"],
            account_status="active",
        )
        self.owner_b = User(
            property_id=self.prop_b.id,
            full_name="Owner B",
            username="owner_cms_b",
            email="owner_cms_b@test.com",
            password_hash=hash_password("TestPass@123"),
            role="HOTEL_OWNER",
            permissions_json=ROLE_DEFAULT_PERMISSIONS["HOTEL_OWNER"],
            account_status="active",
        )
        self.staff_a = User(
            property_id=self.prop_a.id,
            full_name="Staff A",
            username="staff_cms_a",
            email="staff_cms_a@test.com",
            password_hash=hash_password("TestPass@123"),
            role="HOTEL_USER",
            permissions_json=ROLE_DEFAULT_PERMISSIONS["HOTEL_USER"],
            account_status="active",
        )
        self.db.add_all([self.owner_a, self.owner_b, self.staff_a])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _ctx(self, user: User, property_id: int | None = None) -> tuple[User, Property]:
        token, _ = create_access_session(self.db, user, remember_me=False)
        sess = self.db.query(AuthSession).filter(AuthSession.user_id == user.id).order_by(AuthSession.id.desc()).first()
        assert sess is not None
        req = _make_request({SESSION_COOKIE_NAME: token})
        return _resolve_owner_property(request=req, property_id=property_id, session_ctx=(user, sess), db=self.db)

    def test_cms_crud_media_isolation_and_public_slug_integration(self) -> None:
        ctx_a = self._ctx(self.owner_a, self.prop_a.id)
        ctx_b = self._ctx(self.owner_b, self.prop_b.id)

        # 1. Load defaults
        initial = owner_get_booking_engine_settings(ctx=ctx_a, db=self.db)
        self.assertEqual(initial["property_id"], self.prop_a.id)
        self.assertIn(str(self.rt_a.id), initial["room_content"])
        self.assertNotIn(str(self.rt_b.id), initial["room_content"])

        # 2. Cross-property access is rejected (403)
        with self.assertRaises(HTTPException) as cross_exc:
            self._ctx(self.owner_b, self.prop_a.id)
        self.assertEqual(cross_exc.exception.status_code, 403)

        # 3. Hotel Staff (HOTEL_USER) cannot access Hotel Owner CMS
        with self.assertRaises(HTTPException) as staff_exc:
            self._ctx(self.staff_a, self.prop_a.id)
        self.assertEqual(staff_exc.exception.status_code, 403)

        # 4. Update & publish CMS settings for Property A
        updated = owner_update_booking_engine_settings(
            payload={
                "hotel_name_override": "Seafront A Luxury",
                "tagline": "By the Arabian Sea",
                "description": "Updated seafront retreat description.",
                "amenities": ["Infinity Pool", "Free Wi-Fi"],
                "check_in_time": "3:00 PM",
                "check_out_time": "11:00 AM",
                "theme_color": "#0E63C6",
                "is_published": True,
                "room_content": {
                    str(self.rt_a.id): {
                        "description": "Spacious ocean view room",
                        "size": "420 sq.ft",
                        "bed_type": "1 King Bed",
                        "max_adults": 3,
                        "max_children": 1,
                        "amenities": ["Balcony", "Rain Shower"],
                    },
                    # Attempt to inject Property B's room type ID -> must be ignored
                    str(self.rt_b.id): {"description": "Injected"},
                },
            },
            ctx=ctx_a,
            db=self.db,
        )
        self.assertEqual(updated["hotel_name_override"], "Seafront A Luxury")
        self.assertNotIn(str(self.rt_b.id), updated["room_content"])

        # 5. Public Booking Engine by-slug returns published CMS for Property A, None for Property B
        pub_a = get_public_hotel_by_slug("seafront-a", db=self.db)
        self.assertIsNotNone(pub_a.cms)
        self.assertEqual(pub_a.cms["hotel_name_override"], "Seafront A Luxury")
        self.assertEqual(pub_a.cms["room_content"][str(self.rt_a.id)]["size"], "420 sq.ft")

        pub_b = get_public_hotel_by_slug("hilltop-b", db=self.db)
        self.assertIsNone(pub_b.cms)

        # 6. Media upload & delete under isolated temp directory
        import tempfile

        with tempfile.TemporaryDirectory() as tmp_dir, patch(
            "app.services.booking_engine_cms.UPLOAD_ROOT", Path(tmp_dir)
        ):
            b64_png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("ascii")
            media_res = owner_upload_booking_engine_media(
                payload={"content_type": "image/png", "data_base64": b64_png},
                ctx=ctx_a,
            )
            self.assertIn(f"/api/booking-engine/media/{self.prop_a.id}/", media_res["url"])
            self.assertTrue(resolve_property_media_path(self.prop_a.id, media_res["filename"]).is_file())

            owner_delete_booking_engine_media(filename=media_res["filename"], ctx=ctx_a)
            with self.assertRaises(HTTPException):
                resolve_property_media_path(self.prop_a.id, media_res["filename"])

        # 6b. UPLOAD_ROOT env var controls upload, serving, and deletion uniformly
        import os

        with tempfile.TemporaryDirectory() as env_dir, patch.dict(os.environ, {"UPLOAD_ROOT": env_dir}):
            b64_png = base64.b64encode(b"\x89PNG\r\n\x1a\nenvtest").decode("ascii")
            env_res = owner_upload_booking_engine_media(
                payload={"content_type": "image/png", "data_base64": b64_png},
                ctx=ctx_a,
            )
            resolved = resolve_property_media_path(self.prop_a.id, env_res["filename"])
            self.assertTrue(str(resolved).startswith(str(Path(env_dir).resolve())))
            self.assertTrue(resolved.is_file())
            owner_delete_booking_engine_media(filename=env_res["filename"], ctx=ctx_a)
            with self.assertRaises(HTTPException):
                resolve_property_media_path(self.prop_a.id, env_res["filename"])

        # 7. Unmigrated DB table fallback returns defaults safely and rejects write with 503
        with patch("app.services.booking_engine_cms.has_booking_engine_settings_table", return_value=False):
            fallback = owner_get_booking_engine_settings(ctx=ctx_a, db=self.db)
            self.assertFalse(fallback["table_ready"])
            with self.assertRaises(HTTPException) as unmig_exc:
                owner_update_booking_engine_settings(payload={"is_published": True}, ctx=ctx_a, db=self.db)
            self.assertEqual(unmig_exc.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()

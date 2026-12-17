"""Unit tests for standalone public hotel onboarding (/hotel/onboard), short slugs, and /hotel/:slug."""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models import Property, User
from app.routers.public_onboarding import (
    get_public_hotel_by_slug,
    list_hotel_categories,
    preview_hotel_slug,
    submit_public_onboarding,
)
from app.schemas import OnboardPropertyRequest
from app.services.onboarding import (
    HOTEL_CATEGORIES,
    category_to_property_type,
    ensure_unique_slug,
    generate_short_slug,
    sanitize_manual_slug,
    validate_hotel_category,
)


class TestStandalonePublicOnboarding(unittest.TestCase):
    def test_short_slug_generation_examples_and_reserved(self):
        self.assertEqual(generate_short_slug("ABC Villa"), "abc-villa")
        self.assertEqual(generate_short_slug("Grand Ocean Resort"), "grand-ocean-resort")
        self.assertEqual(generate_short_slug("Green Valley Stay"), "green-valley-stay")
        self.assertEqual(generate_short_slug("Royal Palace Hotel"), "royal-palace-hotel")
        self.assertEqual(generate_short_slug("The Axsoras"), "the-axsoras")
        self.assertEqual(generate_short_slug("The Grand Ocean Resort"), "the-grand-ocean-resort")
        self.assertEqual(generate_short_slug("Axsoras Hotel"), "axsoras-hotel")
        self.assertEqual(sanitize_manual_slug("The Axsoras"), "the-axsoras")
        self.assertEqual(
            generate_short_slug("The Grand Luxury Ocean View Resort"),
            "the-grand-ocean-resort",
        )
        self.assertEqual(generate_short_slug("Onboard"), "onboard-hotel")
        with self.assertRaises(HTTPException) as ctx:
            sanitize_manual_slug("dashboard")
        self.assertEqual(ctx.exception.status_code, 422)

    def test_duplicate_slug_handling_and_live_preview(self):
        db = MagicMock()
        db.scalar.side_effect = [101, 102, None]
        self.assertEqual(ensure_unique_slug(db, "abc-villa"), "abc-villa-3")

        db.scalar.side_effect = [105, None]
        self.assertEqual(ensure_unique_slug(db, generate_short_slug("The Axsoras")), "the-axsoras-2")

        db.scalar.side_effect = [None]
        res = preview_hotel_slug(hotel_name="ABC Villa", db=db)
        self.assertEqual(res["slug"], "abc-villa")

    def test_hotel_category_validation_and_public_list(self):
        cats = list_hotel_categories()
        self.assertEqual(cats["categories"], list(HOTEL_CATEGORIES))
        for cat in HOTEL_CATEGORIES:
            self.assertEqual(validate_hotel_category(cat.lower()), cat)
            self.assertIn(
                category_to_property_type(cat),
                {"hotel", "resort", "villa", "homestay", "serviced_apartment"},
            )
        with self.assertRaises(HTTPException) as ctx:
            validate_hotel_category("Castle")
        self.assertEqual(ctx.exception.status_code, 422)

    def test_standalone_public_onboarding_requires_owner_and_creates_property(self):
        db = MagicMock()
        db.scalar.return_value = None

        payload_no_owner = OnboardPropertyRequest(
            hotel_name="ABC Villa",
            city="Goa",
            category="Villa",
            rooms=[{"name": "Pool Villa", "num_rooms": 4, "max_guests": 4, "rate": 6500}],
            owner=None,
        )
        with self.assertRaises(HTTPException) as ctx:
            submit_public_onboarding(payload_no_owner, db=db)
        self.assertEqual(ctx.exception.status_code, 422)

        payload = OnboardPropertyRequest(
            hotel_name="ABC Villa",
            city="Goa",
            category="Villa",
            rooms=[{"name": "Pool Villa", "num_rooms": 4, "max_guests": 4, "rate": 6500}],
            owner={
                "full_name": "Villa Owner",
                "email": "owner@abcvilla.com",
                "phone_number": "9876543210",
                "password": "Password1!",
                "confirm_password": "Password1!",
            },
        )
        with patch.object(db, "flush") as mock_flush:
            def _assign_ids():
                for call in db.add.call_args_list:
                    obj = call[0][0]
                    if getattr(obj, "id", None) is None:
                        obj.id = 701

            mock_flush.side_effect = _assign_ids
            res = submit_public_onboarding(payload, db=db)

        db.commit.assert_called_once()
        self.assertEqual(res.property_id, 701)
        self.assertEqual(res.slug, "abc-villa")
        self.assertEqual(res.category, "Villa")
        self.assertEqual(res.onboarding_url, "/hotel/abc-villa")

    def test_public_hotel_page_lookup_by_slug(self):
        db = MagicMock()
        db.scalar.return_value = Property(
            id=701,
            name="ABC Villa",
            slug="abc-villa",
            category="Villa",
            city="Goa",
            state="Goa",
            onboarding_status="completed",
            is_active=True,
        )
        out = get_public_hotel_by_slug("abc-villa", db=db)
        self.assertEqual(out["slug"], "abc-villa")
        self.assertEqual(out["category"], "Villa")
        self.assertNotIn("owner_id", out)

        db.scalar.return_value = None
        with self.assertRaises(HTTPException) as ctx:
            get_public_hotel_by_slug("missing-hotel", db=db)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_public_onboarding_enforces_india_and_inr_and_cape_vista_slug(self):
        self.assertEqual(
            generate_short_slug("Cape Vista Seafront Resort"),
            "cape-vista-seafront-resort",
        )
        db = MagicMock()
        owner_block = {
            "full_name": "Owner One",
            "email": "owner_in@example.com",
            "phone_number": "9876543210",
            "password": "Password123!",
            "confirm_password": "Password123!",
        }
        bad_country = OnboardPropertyRequest(
            hotel_name="Cape Vista Seafront Resort",
            category="Resort",
            city="Kanyakumari",
            country_code="US",
            currency="INR",
            rooms=[{"name": "Deluxe", "num_rooms": 5, "max_guests": 2, "rate": 4000}],
            owner=owner_block,
        )
        with self.assertRaises(HTTPException) as ctx_c:
            submit_public_onboarding(bad_country, db=db)
        self.assertEqual(ctx_c.exception.status_code, 422)

        bad_currency = OnboardPropertyRequest(
            hotel_name="Cape Vista Seafront Resort",
            category="Resort",
            city="Kanyakumari",
            country_code="IN",
            currency="USD",
            rooms=[{"name": "Deluxe", "num_rooms": 5, "max_guests": 2, "rate": 4000}],
            owner=owner_block,
        )
        with self.assertRaises(HTTPException) as ctx_cur:
            submit_public_onboarding(bad_currency, db=db)
        self.assertEqual(ctx_cur.exception.status_code, 422)

        bad_timezone = OnboardPropertyRequest(
            hotel_name="Cape Vista Seafront Resort",
            category="Resort",
            city="Kanyakumari",
            country_code="IN",
            currency="INR",
            timezone="UTC",
            rooms=[{"name": "Deluxe", "num_rooms": 5, "max_guests": 2, "rate": 4000}],
            owner=owner_block,
        )
        self.assertEqual(
            OnboardPropertyRequest(
                hotel_name="Default TZ Hotel",
                category="Hotel",
                city="Chennai",
                rooms=[{"name": "Standard", "num_rooms": 2, "max_guests": 2, "rate": 2500}],
                owner=owner_block,
            ).timezone,
            "Asia/Kolkata",
        )
        with self.assertRaises(HTTPException) as ctx_tz:
            submit_public_onboarding(bad_timezone, db=db)
        self.assertEqual(ctx_tz.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()

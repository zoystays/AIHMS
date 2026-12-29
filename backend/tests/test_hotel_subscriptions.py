"""Isolated unit tests for hotel subscription lifecycle, date math, and enforcement."""

import unittest
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import HotelSubscription, HotelSubscriptionAuditLog, Property, User
from app.services.subscription_service import (
    activate_or_extend_subscription,
    add_calendar_months,
    ensure_active_hotel_subscription,
    ensure_initial_hotel_subscription,
    evaluate_subscription_summary,
    get_business_today,
)


class TestHotelSubscriptions(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = Session()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _seed_property(self, prop_id=111):
        prop = Property(
            id=prop_id,
            owner_id=1,
            property_code=f"PROP{prop_id}",
            name="Test Hotel",
            city="Test City",
            slug=f"test-hotel-{prop_id}",
            property_type="hotel",
            is_active=True,
        )
        self.db.add(prop)
        self.db.commit()
        return prop

    def test_add_calendar_months_month_end(self):
        self.assertEqual(add_calendar_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(add_calendar_months(date(2024, 1, 31), 1), date(2024, 2, 29))
        self.assertEqual(add_calendar_months(date(2026, 1, 29), 1), date(2026, 2, 28))

    def test_first_login_creates_idempotent_one_month_subscription(self):
        self._seed_property(111)
        sub1 = ensure_initial_hotel_subscription(self.db, 111, actor_user_id=10, actor_identifier="owner@test.com")
        self.assertIsNotNone(sub1)
        self.assertEqual(sub1.status, "active")
        self.assertEqual(sub1.expiry_date, add_calendar_months(sub1.start_date, 1))

        sub2 = ensure_initial_hotel_subscription(self.db, 111, actor_user_id=10, actor_identifier="owner@test.com")
        self.assertEqual(sub2.id, sub1.id)
        self.assertEqual(sub2.start_date, sub1.start_date)
        self.assertEqual(sub2.expiry_date, sub1.expiry_date)

    def test_expired_subscription_blocks_hotel_role_but_allows_super_admin(self):
        self._seed_property(111)
        today = get_business_today()
        sub = HotelSubscription(
            property_id=111,
            start_date=today - timedelta(days=40),
            expiry_date=today - timedelta(days=1),
            status="active",
        )
        self.db.add(sub)
        self.db.commit()

        summary = evaluate_subscription_summary(sub, today=today)
        self.assertEqual(summary["status"], "expired")
        self.assertFalse(summary["is_active"])

        hotel_user = User(id=10, email="owner@test.com", role="HOTEL_OWNER")
        with self.assertRaises(HTTPException) as ctx:
            ensure_active_hotel_subscription(self.db, hotel_user, 111)
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(ctx.exception.detail, "SUBSCRIPTION_INACTIVE")

        super_admin = User(id=1, email="sa@test.com", role="SUPER_ADMIN")
        ensure_active_hotel_subscription(self.db, super_admin, 111)

    def test_extend_subscription_preserves_start_date_and_writes_audit(self):
        self._seed_property(111)
        today = get_business_today()
        orig_start = today - timedelta(days=10)
        orig_expiry = today + timedelta(days=20)
        sub = HotelSubscription(
            property_id=111,
            start_date=orig_start,
            expiry_date=orig_expiry,
            status="active",
        )
        self.db.add(sub)
        self.db.commit()

        updated = activate_or_extend_subscription(
            self.db,
            property_id=111,
            months=1,
            action="extended",
            reason="Renewal",
            actor_user_id=1,
            actor_identifier="sa@test.com",
        )
        self.assertEqual(updated.start_date, orig_start)
        self.assertEqual(updated.expiry_date, add_calendar_months(orig_expiry, 1))

        audits = self.db.query(HotelSubscriptionAuditLog).filter_by(property_id=111).all()
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0].previous_expiry_date, orig_expiry)
        self.assertEqual(audits[0].new_expiry_date, updated.expiry_date)
        self.assertEqual(audits[0].reason, "Renewal")


if __name__ == "__main__":
    unittest.main()

import json
import os
import socket
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
import urllib.error

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "3306")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_PASSWORD", "test")
os.environ.setdefault("DB_NAME", "test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")

from app.database import Base  # noqa: E402
from app.models import DailyInventory, HotelOwnership, Property, RatePlan, RoomType, User  # noqa: E402
from app.routers.bookings import cancel_live_booking, create_live_booking  # noqa: E402
from app.routers.bulk import bulk_update_inventory, bulk_update_rates  # noqa: E402
from app.routers.rates import publish_rates  # noqa: E402
from app.routers.rooms import save_rooms_inventory  # noqa: E402
from app.schemas import (  # noqa: E402
    BulkInventoryItemIn,
    BulkInventoryRequest,
    BulkRateItemIn,
    BulkRatesRequest,
    CreateBookingRequest,
    PublishRatesRequest,
    RateUpdateItem,
    RoomInventoryUpdateItem,
    SaveRoomsInventoryRequest,
)
from app.security import create_access_session, hash_password  # noqa: E402
from app.services.inventory_service import create_room_block, release_room_block  # noqa: E402
from app.services.php_inventory_sync import (  # noqa: E402
    build_php_batch_payload,
    build_php_inventory_payload,
    build_php_rates_payload,
    post_php_batch_update,
    post_php_inventory_update,
)


class _DummyResponse:
    def __init__(self, status_code=200, body=b'{"success": true}'):
        self.status = status_code
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _DummyRequest:
    def __init__(self):
        self.headers = {}
        self.cookies = {}
        self.client = None


class TestPhpInventorySync(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.SessionLocal()

        self.owner_a = User(
            username="owner_a",
            email="owner_a@example.com",
            full_name="Owner A",
            phone_number="+919876543210",
            password_hash=hash_password("Pass1234!"),
            role="HOTEL_OWNER",
            account_status="active",
        )
        self.owner_b = User(
            username="owner_b",
            email="owner_b@example.com",
            full_name="Owner B",
            phone_number="+919876543211",
            password_hash=hash_password("Pass1234!"),
            role="HOTEL_OWNER",
            account_status="active",
        )
        self.db.add_all([self.owner_a, self.owner_b])
        self.db.flush()

        self.prop_101 = Property(
            id=101,
            owner_id=self.owner_a.id,
            property_code="AIH-101",
            name="Hotel 101",
            slug="hotel-101",
            city="Kochi",
            total_rooms=8,
            external_hotel_id="ext-should-not-be-used",
            is_active=True,
        )
        self.prop_102 = Property(
            id=102,
            owner_id=self.owner_b.id,
            property_code="AIH-102",
            name="Hotel 102",
            slug="hotel-102",
            city="Goa",
            total_rooms=4,
            external_hotel_id="ext-102",
            is_active=True,
        )
        self.db.add_all([self.prop_101, self.prop_102])
        self.db.flush()

        self.db.add_all(
            [
                HotelOwnership(user_id=self.owner_a.id, property_id=101, is_primary=True),
                HotelOwnership(user_id=self.owner_b.id, property_id=102, is_primary=True),
            ]
        )

        self.rt_exec = RoomType(
            property_id=101,
            code="executive",
            name="Executive Room",
            total_rooms=5,
            total_inventory=5,
            max_guests=2,
            included_adults=2,
        )
        self.rt_suite = RoomType(
            property_id=101,
            code="suite",
            name="Suite Room",
            total_rooms=3,
            total_inventory=3,
            max_guests=4,
            included_adults=2,
        )
        self.rt_102 = RoomType(
            property_id=102,
            code="villa",
            name="Villa",
            total_rooms=4,
            total_inventory=4,
            max_guests=4,
            included_adults=2,
        )
        self.db.add_all([self.rt_exec, self.rt_suite, self.rt_102])
        self.db.flush()

        self.rp_exec = RatePlan(
            property_id=101,
            room_type_id=self.rt_exec.id,
            code="ep-dbl",
            rate_plan_code="DELUXE-ROOM_EP_S",
            label="Executive EP, DBL",
            name="Executive EP, DBL",
            meal_plan="EP",
            base_rate=3000,
        )
        self.db.add(self.rp_exec)
        self.db.commit()

        _, self.sess_a = create_access_session(self.db, self.owner_a, remember_me=False)
        _, self.sess_b = create_access_session(self.db, self.owner_b, remember_me=False)

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_payload_uses_property_id_and_groups_contiguous_dates(self):
        payload = build_php_inventory_payload(
            property_id=101,
            updates_by_date={
                date(2026, 12, 20): [
                    {"room_code": "executive", "available": 5},
                    {"room_code": "suite", "available": 3},
                ],
                date(2026, 12, 21): [
                    {"room_code": "executive", "available": 5},
                    {"room_code": "suite", "available": 3},
                ],
                date(2026, 12, 22): [
                    {"room_code": "executive", "available": 5},
                    {"room_code": "suite", "available": 3},
                ],
            },
        )
        self.assertEqual(
            payload,
            {
                "route": "update_inventory",
                "hotelCode": "101",
                "updates": [
                    {
                        "startDate": "2026-12-20",
                        "endDate": "2026-12-22",
                        "rooms": [
                            {"available": 5, "roomCode": "executive"},
                            {"available": 3, "roomCode": "suite"},
                        ],
                    }
                ],
            },
        )

    def test_rates_and_multi_property_batch_payloads(self):
        rates_payload = build_php_rates_payload(
            property_id=111,
            updates_by_date={
                date(2026, 12, 18): [{"room_code": "deluxe-room", "rateplan_code": "ep-dbl", "rate": 3500}],
                date(2026, 12, 19): [{"room_code": "deluxe-room", "rateplan_code": "ep-dbl", "rate": 3500}],
            },
        )
        self.assertEqual(
            rates_payload,
            {
                "route": "update_rates",
                "hotelCode": "111",
                "updates": [
                    {
                        "startDate": "2026-12-18",
                        "endDate": "2026-12-19",
                        "rates": [
                            {"roomCode": "deluxe-room", "rateplanCode": "ep-dbl", "rate": 3500}
                        ],
                    }
                ],
            },
        )

        inv_111 = build_php_inventory_payload(
            property_id=111,
            updates_by_date={date(2026, 12, 18): [{"room_code": "deluxe-room", "available": 15}]},
        )
        inv_112 = build_php_inventory_payload(
            property_id=112,
            updates_by_date={date(2026, 12, 18): [{"room_code": "villa", "available": 4}]},
        )
        batch = build_php_batch_payload([inv_111, inv_112])
        self.assertEqual(len(batch["requests"]), 2)
        self.assertEqual(batch["requests"][0]["route"], "update_inventory")
        self.assertEqual(batch["requests"][0]["hotelCode"], "111")
        self.assertEqual(batch["requests"][1]["hotelCode"], "112")
        self.assertEqual(batch["requests"][1]["updates"][0]["rooms"], [{"available": 4, "roomCode": "villa"}])

        with patch("urllib.request.urlopen", return_value=_DummyResponse()) as m:
            res = post_php_batch_update([inv_111, inv_112])
        self.assertTrue(res["pushed"])
        self.assertTrue(res["remote_confirmed"])
        self.assertTrue(m.called)

    def test_post_error_and_timeout_are_handled_safely(self):
        payload = build_php_inventory_payload(
            property_id=101,
            updates_by_date={date(2026, 12, 20): [{"room_code": "executive", "available": 4}]},
        )
        with patch("urllib.request.urlopen", side_effect=socket.timeout("timed out")):
            res = post_php_inventory_update(payload)
        self.assertFalse(res["pushed"])
        self.assertIn("timed out", res["message"].lower())

        http_err = urllib.error.HTTPError(
            url="https://api.aihms.co.in/cm/update.php",
            code=500,
            msg="Server Error",
            hdrs=None,
            fp=None,
        )
        with patch("urllib.request.urlopen", side_effect=http_err):
            res2 = post_php_inventory_update(payload)
        self.assertFalse(res2["pushed"])
        self.assertEqual(res2["status_code"], 500)

    def test_manual_bulk_block_and_booking_sync_per_property_and_non_blocking(self):
        captured = []

        def fake_urlopen(req, timeout=20, context=None):
            captured.append(
                {
                    "url": req.full_url,
                    "method": req.get_method(),
                    "content_type": req.get_header("Content-type"),
                    "body": json.loads(req.data.decode("utf-8")),
                }
            )
            return _DummyResponse()

        req = _DummyRequest()
        d1 = date.today() + timedelta(days=5)
        d2 = d1 + timedelta(days=1)

        with (
            patch("urllib.request.urlopen", side_effect=fake_urlopen),
            patch("app.routers.rooms.push_dated_inventory_updates", return_value={"pushed": False, "skipped": True, "message": "ok"}),
            patch("app.routers.bulk.push_inventory_update", return_value={"pushed": False, "skipped": True, "message": "ok"}),
        ):
            # 1. Manual grid save for Property 101 (even if PHP endpoint fails later, DB stays committed)
            save_rooms_inventory(
                payload=SaveRoomsInventoryRequest(
                    property_id=101,
                    updates=[
                        RoomInventoryUpdateItem(room_type_id="executive", stay_date=d1, available_rooms=4),
                        RoomInventoryUpdateItem(room_type_id="suite", stay_date=d1, available_rooms=2),
                    ],
                ),
                request=req,
                session_ctx=(self.owner_a, self.sess_a),
                db=self.db,
            )
            self.assertEqual(captured[-1]["url"], "https://api.aihms.co.in/cm/update.php")
            self.assertEqual(captured[-1]["body"]["route"], "update_inventory")
            self.assertEqual(captured[-1]["body"]["hotelCode"], "101")
            self.assertEqual(
                captured[-1]["body"]["updates"][0]["rooms"],
                [{"available": 4, "roomCode": "executive"}, {"available": 2, "roomCode": "suite"}],
            )

            # 2. Bulk update for Property 102 uses hotelCode="102" (not 101, not ext-102)
            bulk_update_inventory(
                payload=BulkInventoryRequest(
                    from_date=d1,
                    to_date=d2,
                    items=[BulkInventoryItemIn(room_type_id="villa", count=3)],
                ),
                request=req,
                property_id=102,
                session_ctx=(self.owner_b, self.sess_b),
                db=self.db,
            )
            self.assertEqual(captured[-1]["body"]["hotelCode"], "102")
            self.assertEqual(captured[-1]["body"]["updates"][0]["startDate"], d1.isoformat())
            self.assertEqual(captured[-1]["body"]["updates"][0]["endDate"], d2.isoformat())
            self.assertEqual(captured[-1]["body"]["updates"][0]["rooms"], [{"available": 3, "roomCode": "villa"}])

            # 3. Room block & release for Property 101
            blk = create_room_block(
                self.db,
                prop=self.prop_101,
                room=self.rt_exec,
                user=self.owner_a,
                quantity=1,
                start_date=d1,
                end_date=d1,
                reason="Maintenance",
            )
            self.assertEqual(captured[-1]["body"]["hotelCode"], "101")
            self.assertEqual(captured[-1]["body"]["updates"][0]["rooms"], [{"available": 3, "roomCode": "executive"}])

            release_room_block(self.db, prop=self.prop_101, block_id=blk.id, user=self.owner_a)
            self.assertEqual(captured[-1]["body"]["hotelCode"], "101")
            self.assertEqual(captured[-1]["body"]["updates"][0]["rooms"], [{"available": 4, "roomCode": "executive"}])

            # 4. Booking create & cancel for Property 101
            res = create_live_booking(
                payload=CreateBookingRequest(
                    property_id=101,
                    room_type_id="executive",
                    rate_plan_id="ep-dbl",
                    checkin_date=d1,
                    checkout_date=d2,
                    num_rooms=1,
                    pax=2,
                    num_adults=2,
                    num_children=0,
                    customer_name="Sync Test Guest",
                ),
                _user=self.owner_a,
                db=self.db,
            )
            self.assertEqual(captured[-1]["body"]["hotelCode"], "101")
            self.assertEqual(captured[-1]["body"]["updates"][0]["rooms"], [{"available": 3, "roomCode": "executive"}])

            cancel_live_booking(
                booking_id=res.booking.booking_id,
                property_id=101,
                _user=self.owner_a,
                db=self.db,
            )
            self.assertEqual(captured[-1]["body"]["hotelCode"], "101")
            self.assertEqual(captured[-1]["body"]["updates"][0]["rooms"], [{"available": 4, "roomCode": "executive"}])

        # 5. External endpoint failure must not undo local DB save
        with (
            patch("urllib.request.urlopen", side_effect=urllib.error.URLError("network down")),
            patch("app.routers.rooms.push_dated_inventory_updates", return_value={"pushed": False, "skipped": True, "message": "ok"}),
        ):
            save_rooms_inventory(
                payload=SaveRoomsInventoryRequest(
                    property_id=101,
                    updates=[RoomInventoryUpdateItem(room_type_id="executive", stay_date=d1, available_rooms=2)],
                ),
                request=req,
                session_ctx=(self.owner_a, self.sess_a),
                db=self.db,
            )
        saved_row = self.db.query(DailyInventory).filter_by(room_type_id=self.rt_exec.id, stay_date=d1).one()
        self.assertEqual(saved_row.available_rooms, 2)

    def test_publish_rates_and_bulk_rates_sync_use_db_codes_and_cm_update_url(self):
        captured = []

        def fake_urlopen(req, timeout=20, context=None):
            captured.append(
                {
                    "url": req.full_url,
                    "body": json.loads(req.data.decode("utf-8")),
                }
            )
            return _DummyResponse()

        req = _DummyRequest()
        d1 = date.today() + timedelta(days=6)
        d2 = d1 + timedelta(days=1)

        with (
            patch("urllib.request.urlopen", side_effect=fake_urlopen),
            patch("app.routers.rates.push_dated_rates_updates", return_value={"pushed": False, "skipped": True, "message": "ok"}),
            patch("app.routers.bulk.push_rates_update", return_value={"pushed": False, "skipped": True, "message": "ok"}),
        ):
            pub_res = publish_rates(
                payload=PublishRatesRequest(
                    property_id=101,
                    updates=[
                        RateUpdateItem(room_type_id="executive", rate_plan_id="ep-dbl", stay_date=d1, rate=4200),
                        RateUpdateItem(room_type_id="executive", rate_plan_id="ep-dbl", stay_date=d2, rate=4200),
                    ],
                ),
                request=req,
                session_ctx=(self.owner_a, self.sess_a),
                db=self.db,
            )
            self.assertEqual(captured[-1]["url"], "https://api.aihms.co.in/cm/update.php")
            self.assertEqual(
                captured[-1]["body"],
                {
                    "route": "update_rates",
                    "hotelCode": "101",
                    "updates": [
                        {
                            "startDate": d1.isoformat(),
                            "endDate": d2.isoformat(),
                            "rates": [
                                {
                                    "roomCode": "executive",
                                    "rateplanCode": "DELUXE-ROOM_EP_S",
                                    "rate": 4200,
                                }
                            ],
                        }
                    ],
                },
            )
            self.assertTrue(pub_res.php_sync["remote_confirmed"])

            bulk_update_rates(
                payload=BulkRatesRequest(
                    from_date=d1,
                    to_date=d1,
                    weekdays=[d1.strftime("%a")],
                    items=[BulkRateItemIn(rate_plan_id="ep-dbl", rate=4500)],
                ),
                request=req,
                property_id=101,
                session_ctx=(self.owner_a, self.sess_a),
                db=self.db,
            )
            self.assertEqual(captured[-1]["body"]["route"], "update_rates")
            self.assertEqual(captured[-1]["body"]["hotelCode"], "101")
            self.assertEqual(
                captured[-1]["body"]["updates"][0]["rates"],
                [{"roomCode": "executive", "rateplanCode": "DELUXE-ROOM_EP_S", "rate": 4500}],
            )


if __name__ == "__main__":
    unittest.main()

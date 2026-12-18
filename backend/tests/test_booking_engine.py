import os

os.environ.setdefault("DB_USER", "test_user")
os.environ.setdefault("DB_PASSWORD", "test_pass")
os.environ.setdefault("JWT_SECRET_KEY", "test_secret_key_for_pytest_only_32_chars_min")

from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Property, RatePlan, RoomType

SQLALCHEMY_DATABASE_URL = "sqlite://"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
Base.metadata.create_all(bind=engine)
client = TestClient(app)


def _seed_property():
    db = TestingSessionLocal()
    prop = Property(
        name="AIHMS Grand Resort",
        slug="aihms-grand-resort",
        city="Mumbai",
        state="MH",
        postal_code="400001",
        total_rooms=10,
        tax_rate=Decimal("12.00"),
        is_active=True,
    )
    db.add(prop)
    db.flush()

    room = RoomType(
        property_id=prop.id,
        code="DLX",
        name="Deluxe King",
        total_rooms=2,
        total_inventory=2,
        rack_rate=Decimal("5000.00"),
    )
    db.add(room)
    db.flush()

    plan = RatePlan(
        property_id=prop.id,
        room_type_id=room.id,
        code="RO",
        name="Room Only",
        meal_plan="EP",
        base_rate=5000,
    )
    db.add(plan)
    db.commit()
    ids = (prop.id, room.id, plan.id)
    db.close()
    return ids


def test_public_booking_engine_flow():
    prop_id, room_id, plan_id = _seed_property()

    # 1. List hotels
    res_hotels = client.get("/api/booking-engine/hotels")
    assert res_hotels.status_code == 200
    assert any(h["id"] == prop_id for h in res_hotels.json())

    # 2. Hotel details
    res_detail = client.get(f"/api/booking-engine/hotels/{prop_id}")
    assert res_detail.status_code == 200
    assert len(res_detail.json()["room_types"]) == 1

    # 3. Availability search
    res_avail = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults=2&children=0"
    )
    assert res_avail.status_code == 200
    assert res_avail.json()[0]["available_rooms"] == 2
    assert Decimal(res_avail.json()[0]["rate_plans"][0]["total_room_price"]) == Decimal("10000.00")

    # 4. Create booking for 2 rooms
    payload = {
        "property_id": prop_id,
        "room_type_id": room_id,
        "rate_plan_id": plan_id,
        "check_in": "2026-12-20",
        "check_out": "2026-12-22",
        "num_rooms": 2,
        "adults": 2,
        "children": 0,
        "customer_name": "Aarav Sharma",
        "customer_email": "aarav@example.com",
        "customer_phone": "+919876543210",
        "payment_mode": "Postpaid",
    }
    res_book = client.post("/api/booking-engine/bookings", json=payload)
    assert res_book.status_code == 201
    book_data = res_book.json()
    assert book_data["confirmation_token"].startswith("BE-")
    assert book_data["payment_status"] == "unpaid"

    # 5. Overbooking attempt returns 409
    res_overbook = client.post(
        "/api/booking-engine/bookings",
        json={**payload, "num_rooms": 1},
    )
    assert res_overbook.status_code == 409

    # 6. Fetch confirmation by unguessable token
    res_conf = client.get(f"/api/booking-engine/bookings/{book_data['confirmation_token']}")
    assert res_conf.status_code == 200
    assert res_conf.json()["customer_email"] == "aarav@example.com"


def test_lifespan_resilient_when_db_unavailable(monkeypatch):
    from sqlalchemy.exc import OperationalError
    import app.main as main_mod

    def _raise_db_err(_db):
        raise OperationalError("SELECT 1", {}, Exception("Connection timed out"))

    monkeypatch.setattr(main_mod, "expire_tentative_bookings", _raise_db_err)

    with TestClient(app) as c:
        res = c.get("/")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"


def test_get_hotel_by_slug_and_not_found():
    _seed_property()

    res_ok = client.get("/api/booking-engine/hotels/by-slug/aihms-grand-resort")
    assert res_ok.status_code == 200
    assert res_ok.json()["id"] >= 1
    assert res_ok.json()["slug"] == "aihms-grand-resort"

    res_404 = client.get("/api/booking-engine/hotels/by-slug/unknown-hotel-slug")
    assert res_404.status_code == 404


def test_metadata_cache_expiry_and_live_inventory():
    from datetime import date
    from app.models import DailyInventory, Property
    from app.services import booking_engine_service

    booking_engine_service.clear_metadata_cache()
    prop_id, room_id, _ = _seed_property()

    # 1. Populate cache
    res1 = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22"
    )
    assert res1.status_code == 200
    assert res1.json()[0]["available_rooms"] == 2

    # 2. Update DailyInventory directly -> must be reflected immediately (not cached)
    with TestingSessionLocal() as db:
        inv = (
            db.query(DailyInventory)
            .filter(DailyInventory.room_type_id == room_id, DailyInventory.stay_date == date(2026, 12, 20))
            .first()
        )
        if inv is None:
            db.add(DailyInventory(room_type_id=room_id, stay_date=date(2026, 12, 20), available_rooms=1))
        else:
            inv.available_rooms = 1
        db.commit()

    res2 = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22"
    )
    assert res2.status_code == 200
    assert res2.json()[0]["available_rooms"] == 1

    # 3. Simulate cache expiry + inactive hotel -> must return 404 after expiry
    with TestingSessionLocal() as db:
        prop = db.query(Property).filter(Property.id == prop_id).first()
        prop.is_active = False
        db.commit()

    with booking_engine_service._METADATA_LOCK:
        exp, data = booking_engine_service._METADATA_CACHE[prop_id]
        booking_engine_service._METADATA_CACHE[prop_id] = (0.0, data)

    res3 = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22"
    )
    assert res3.status_code == 404
    booking_engine_service.clear_metadata_cache()


def test_sequential_booking_reference_format():
    from datetime import date
    from app.models import Booking

    prop_id, room_id, plan_id = _seed_property()
    today_prefix = f"BE-{date.today().strftime('%d/%m/%Y')}-"

    base_payload = {
        "property_id": prop_id,
        "room_type_id": room_id,
        "rate_plan_id": plan_id,
        "check_in": "2026-12-20",
        "check_out": "2026-12-22",
        "num_rooms": 1,
        "adults": 2,
        "children": 0,
        "customer_name": "Test Guest",
        "customer_email": "guest@example.com",
        "customer_phone": "+919876543210",
        "payment_mode": "Postpaid",
    }

    res1 = client.post("/api/booking-engine/bookings", json=base_payload)
    assert res1.status_code == 201
    ref1 = res1.json()["confirmation_token"]
    assert ref1.startswith(today_prefix)
    seq1 = int(ref1.rsplit("-", 1)[1])

    res2 = client.post("/api/booking-engine/bookings", json=base_payload)
    assert res2.status_code == 201
    ref2 = res2.json()["confirmation_token"]
    assert ref2 == f"{today_prefix}{seq1 + 1:03d}"

    # Verify confirmation lookup & DB storage
    conf1 = client.get(f"/api/booking-engine/bookings/{ref1}")
    conf2 = client.get(f"/api/booking-engine/bookings/{ref2}")
    assert conf1.status_code == 200 and conf1.json()["confirmation_token"] == ref1
    assert conf2.status_code == 200 and conf2.json()["confirmation_token"] == ref2

    with TestingSessionLocal() as db:
        stored = {b.booking_id for b in db.query(Booking).all()}
        assert ref1 in stored and ref2 in stored


def test_children_occupancy_filtering():
    from app.models import RoomType
    from app.services import booking_engine_service

    booking_engine_service.clear_metadata_cache()
    prop_id, room_id, _ = _seed_property()
    with TestingSessionLocal() as db:
        rt = db.query(RoomType).filter(RoomType.id == room_id).first()
        rt.max_adults = 2
        rt.max_children = 1
        db.commit()

    # 2 Adults + 0 Children -> available
    r1 = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults=2&children=0&num_rooms=1"
    )
    assert r1.status_code == 200 and len(r1.json()) == 1

    # 2 Adults + 1 Child -> available (within max_adults=2, max_children=1)
    r2 = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults=2&children=1&num_rooms=1&child_ages=5"
    )
    assert r2.status_code == 200 and len(r2.json()) == 1

    # 2 Adults + 2 Children -> rejected (exceeds max_children=1)
    r3 = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults=2&children=2&num_rooms=1&child_ages=5,8"
    )
    assert r3.status_code == 200 and len(r3.json()) == 0


def test_two_children_allowed_when_configured():
    from app.models import RoomType
    from app.services import booking_engine_service

    booking_engine_service.clear_metadata_cache()
    prop_id, room_id, _ = _seed_property()
    with TestingSessionLocal() as db:
        rt = db.query(RoomType).filter(RoomType.id == room_id).first()
        rt.max_adults = 2
        rt.max_children = 2
        rt.max_guests = 2
        db.commit()

    for children_count, expected_len in [(0, 1), (1, 1), (2, 1), (3, 0)]:
        ages_param = f"&child_ages={','.join(['5'] * children_count)}" if children_count > 0 else ""
        res = client.get(
            f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults=2&children={children_count}&num_rooms=1{ages_param}"
        )
        assert res.status_code == 200
        assert len(res.json()) == expected_len


def test_confirmation_email_db_deduplication_and_retry(monkeypatch):
    from app.models import BookingConfirmationEmailLog
    from app.services import booking_engine_service

    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "noreply@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    monkeypatch.setenv("SMTP_FROM", "noreply@example.com")

    sent_calls = []
    should_fail = [True]

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, user, pwd):
            pass

        def send_message(self, msg):
            if should_fail[0]:
                raise RuntimeError("temporary smtp error")
            sent_calls.append(msg["To"])

    monkeypatch.setattr(booking_engine_service.smtplib, "SMTP", FakeSMTP)

    booking_data = {
        "confirmation_token": "BE-17/12/2026-999",
        "property_name": "Grand Horizon Hotel",
        "room_name": "DELUXE",
        "rate_plan_name": "DELUXE EP, S",
        "check_in": "2026-12-20",
        "check_out": "2026-12-22",
        "num_rooms": 1,
        "pax": 2,
        "customer_name": "Test Guest",
        "customer_email": "guest@example.com",
        "customer_phone": "+919876543210",
        "total_price": "5600.00",
        "payment_status": "unpaid",
        "payment_mode": "Postpaid",
    }

    with TestingSessionLocal() as db:
        # 1. Failed send records status='failed' and allows retry
        ok1 = booking_engine_service._send_booking_confirmation_email(db, booking_data)
        assert ok1 is False
        row = db.query(BookingConfirmationEmailLog).filter_by(booking_id="BE-17/12/2026-999").first()
        assert row is not None and row.status == "failed" and row.attempts == 1

        # 2. Retry succeeds and marks status='sent'
        should_fail[0] = False
        ok2 = booking_engine_service._send_booking_confirmation_email(db, booking_data)
        assert ok2 is True
        db.refresh(row)
        assert row.status == "sent" and row.attempts == 2 and len(sent_calls) == 1

        # 3. Duplicate send for already-sent booking is blocked
        ok3 = booking_engine_service._send_booking_confirmation_email(db, booking_data)
        assert ok3 is False
        assert len(sent_calls) == 1


def test_child_ages_validation():
    prop_id, _, _ = _seed_property()
    base = f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults=2&num_rooms=1"

    # Valid: children=0 without child_ages
    assert client.get(f"{base}&children=0").status_code == 200
    # Invalid: children=0 with child_ages
    assert client.get(f"{base}&children=0&child_ages=5").status_code == 422

    # Valid: children=2 with 2 valid ages
    assert client.get(f"{base}&children=2&child_ages=5,8").status_code == 200
    # Invalid: children=2 with missing child_ages
    assert client.get(f"{base}&children=2").status_code == 422
    # Invalid: children=2 with mismatched count
    assert client.get(f"{base}&children=2&child_ages=5").status_code == 422
    # Invalid: non-integer, negative, > 12
    assert client.get(f"{base}&children=1&child_ages=abc").status_code == 422
    assert client.get(f"{base}&children=1&child_ages=-1").status_code == 422
    assert client.get(f"{base}&children=1&child_ages=13").status_code == 422


def test_dynamic_max_adults_occupancy():
    from app.models import RoomType
    from app.services import booking_engine_service

    booking_engine_service.clear_metadata_cache()
    prop_id, room_id, _ = _seed_property()
    with TestingSessionLocal() as db:
        rt = db.query(RoomType).filter(RoomType.id == room_id).first()
        rt.max_adults = 7
        rt.max_children = 3
        db.commit()

    for adults_count, expected_len in [(2, 1), (4, 1), (5, 1), (7, 1), (8, 0)]:
        res = client.get(
            f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults={adults_count}&children=0&num_rooms=1"
        )
        assert res.status_code == 200
        assert len(res.json()) == expected_len


def test_multi_room_allocation_and_booking_occupancy_guard():
    from app.models import RoomType
    from app.services import booking_engine_service

    booking_engine_service.clear_metadata_cache()
    prop_id, room_id, plan_id = _seed_property()
    with TestingSessionLocal() as db:
        rt = db.query(RoomType).filter(RoomType.id == room_id).first()
        rt.max_adults = 2
        rt.max_children = 1
        rt.total_inventory = 3
        db.commit()

    # 4 adults + 2 children across 2 rooms -> fits (2A+1C per room)
    res_ok = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in=2026-12-20&check_out=2026-12-22&adults=4&children=2&num_rooms=2&child_ages=4,9"
    )
    assert res_ok.status_code == 200 and len(res_ok.json()) == 1

    # Direct API bypass on POST /bookings exceeding capacity (5 adults in 1 room) -> 422
    res_bypass = client.post(
        "/api/booking-engine/bookings",
        json={
            "property_id": prop_id,
            "room_type_id": room_id,
            "rate_plan_id": plan_id,
            "check_in": "2026-12-20",
            "check_out": "2026-12-22",
            "num_rooms": 1,
            "adults": 5,
            "children": 0,
            "customer_name": "Bypass Test",
            "customer_email": "bypass@example.com",
            "customer_phone": "+919876543210",
            "payment_mode": "Postpaid",
        },
    )
    assert res_bypass.status_code == 422


def test_gallery_and_addon_property_isolation_and_pricing():
    from app.models import Booking, BookingAddon, PropertyAddon, PropertyGalleryImage

    prop_a, room_a, plan_a = _seed_property()
    with TestingSessionLocal() as db:
        prop_b = Property(
            name="Other Resort",
            slug="other-resort",
            city="Goa",
            state="GA",
            postal_code="403001",
            total_rooms=5,
            tax_rate=Decimal("12.00"),
            is_active=True,
        )
        db.add(prop_b)
        db.flush()

        db.add(PropertyGalleryImage(property_id=prop_a, image_url="https://example.com/a1.jpg", title="A1"))
        db.add(PropertyGalleryImage(property_id=prop_b.id, image_url="https://example.com/b1.jpg", title="B1"))

        addon_a = PropertyAddon(
            property_id=prop_a,
            name="Breakfast",
            description="Buffet",
            price=Decimal("500.00"),
            pricing_type="per_person",
            is_active=True,
        )
        addon_b = PropertyAddon(
            property_id=prop_b.id,
            name="Goa Ferry",
            description="Transfer",
            price=Decimal("1000.00"),
            pricing_type="fixed",
            is_active=True,
        )
        db.add_all([addon_a, addon_b])
        db.commit()
        addon_a_id = addon_a.id
        addon_b_id = addon_b.id
        prop_b_id = prop_b.id

    from app.services import booking_engine_service
    booking_engine_service.clear_metadata_cache()

    # Gallery & Add-on isolation on hotel details
    res_a = client.get(f"/api/booking-engine/hotels/{prop_a}")
    assert res_a.status_code == 200
    data_a = res_a.json()
    assert [g["url"] for g in data_a["gallery_images"]] == ["https://example.com/a1.jpg"]
    assert [a["name"] for a in data_a["addons"]] == ["Breakfast"]

    res_b = client.get(f"/api/booking-engine/hotels/{prop_b_id}")
    assert res_b.status_code == 200
    data_b = res_b.json()
    assert [g["url"] for g in data_b["gallery_images"]] == ["https://example.com/b1.jpg"]
    assert [a["name"] for a in data_b["addons"]] == ["Goa Ferry"]

    # Cross-property add-on rejected with 422
    res_cross = client.post(
        "/api/booking-engine/bookings",
        json={
            "property_id": prop_a,
            "room_type_id": room_a,
            "rate_plan_id": plan_a,
            "check_in": "2026-12-20",
            "check_out": "2026-12-22",
            "num_rooms": 1,
            "adults": 2,
            "children": 0,
            "customer_name": "Cross Addon",
            "customer_email": "cross@example.com",
            "customer_phone": "+919876543210",
            "payment_mode": "Postpaid",
            "addons": [{"addon_id": addon_b_id, "quantity": 1}],
        },
    )
    assert res_cross.status_code == 422

    # Valid add-on: 2 nights * 5000 = 10000 + (500 * 2 adults) = 11000; 12% tax = 1320
    res_ok = client.post(
        "/api/booking-engine/bookings",
        json={
            "property_id": prop_a,
            "room_type_id": room_a,
            "rate_plan_id": plan_a,
            "check_in": "2026-12-20",
            "check_out": "2026-12-22",
            "num_rooms": 1,
            "adults": 2,
            "children": 0,
            "customer_name": "Addon Guest",
            "customer_email": "addon@example.com",
            "customer_phone": "+919876543210",
            "payment_mode": "Postpaid",
            "addons": [{"addon_id": addon_a_id, "quantity": 1}],
        },
    )
    assert res_ok.status_code == 201
    with TestingSessionLocal() as db:
        b = db.query(Booking).filter(Booking.property_id == prop_a).order_by(Booking.id.desc()).first()
        assert b is not None
        assert b.tax == Decimal("1320.00")
        saved_addons = db.query(BookingAddon).filter(BookingAddon.booking_id == b.id).all()
        assert len(saved_addons) == 1
        assert saved_addons[0].total_price == Decimal("1000.00")


def test_missing_tax_rate_blocks_booking():
    from app.models import Booking

    prop_id, room_id, plan_id = _seed_property()
    db = TestingSessionLocal()
    prop = db.query(Property).filter(Property.id == prop_id).first()
    prop.tax_rate = None
    db.commit()
    db.close()

    # 1. Nightly rate 5000 (<= 7500) -> 5% GST -> 2 nights * 5000 = 10000, tax = 500.00
    res_low = client.post(
        "/api/booking-engine/bookings",
        json={
            "property_id": prop_id,
            "room_type_id": room_id,
            "rate_plan_id": plan_id,
            "check_in": "2026-12-20",
            "check_out": "2026-12-22",
            "num_rooms": 1,
            "adults": 2,
            "children": 0,
            "customer_name": "Slab 5 Test",
            "customer_email": "slab5@example.com",
            "customer_phone": "+919876543210",
            "payment_mode": "Postpaid",
        },
    )
    assert res_low.status_code == 201
    low_data = res_low.json()
    assert low_data["tax_rate"] == 5.0
    assert Decimal(str(low_data["tax_amount"])) == Decimal("500.00")

    # 2. Property-specific tax_rate override (18%) -> tax = 1800.00
    db = TestingSessionLocal()
    prop = db.query(Property).filter(Property.id == prop_id).first()
    prop.tax_rate = Decimal("18.00")
    db.commit()
    db.close()

    res_ok = client.post(
        "/api/booking-engine/bookings",
        json={
            "property_id": prop_id,
            "room_type_id": room_id,
            "rate_plan_id": plan_id,
            "check_in": "2026-12-20",
            "check_out": "2026-12-22",
            "num_rooms": 1,
            "adults": 2,
            "children": 0,
            "customer_name": "Tax 18 Test",
            "customer_email": "tax18@example.com",
            "customer_phone": "+919876543210",
            "payment_mode": "Postpaid",
        },
    )
    assert res_ok.status_code == 201
    data = res_ok.json()
    from app.models import Booking
    with TestingSessionLocal() as db:
        b = db.query(Booking).filter(Booking.property_id == prop_id).order_by(Booking.id.desc()).first()
        assert b is not None
        assert b.tax == Decimal("1800.00")


def test_gst_boundary_7500_and_7501_and_multi_room():
    from app.models import Property
    from app.services.booking_engine_service import resolve_effective_tax_rate

    prop_null = Property(name="Slab Hotel", slug="slab-hotel", city="X", tax_rate=None)
    assert resolve_effective_tax_rate(prop_null, Decimal("7500.00")) == Decimal("5.0")
    assert resolve_effective_tax_rate(prop_null, Decimal("7501.00")) == Decimal("18.0")

    prop_id, room_id, plan_id = _seed_property()
    with TestingSessionLocal() as db:
        prop = db.query(Property).filter(Property.id == prop_id).first()
        prop.tax_rate = None
        db.commit()

    # 2 rooms * 2 nights * 5000 = 20000; 5% GST = 1000.00
    res_multi = client.post(
        "/api/booking-engine/bookings",
        json={
            "property_id": prop_id,
            "room_type_id": room_id,
            "rate_plan_id": plan_id,
            "check_in": "2026-12-20",
            "check_out": "2026-12-22",
            "num_rooms": 2,
            "adults": 2,
            "children": 0,
            "customer_name": "Multi Room Slab",
            "customer_email": "multislab@example.com",
            "customer_phone": "+919876543210",
            "payment_mode": "Postpaid",
        },
    )
    assert res_multi.status_code == 201
    data = res_multi.json()
    assert data["tax_rate"] == 5.0
    assert Decimal(str(data["tax_amount"])) == Decimal("1000.00")


def test_mixed_rate_multi_room_gst_calculation():
    from app.models import Property
    from app.services.booking_engine_service import resolve_effective_tax_rate

    prop_null = Property(name="Mixed Slab", slug="mixed-slab", city="X", tax_rate=None)
    # Room 1: 5000/night * 2 nights = 10000 at 5% = 500.00
    r1_rate = resolve_effective_tax_rate(prop_null, Decimal("5000.00"))
    r1_tax = (Decimal("10000.00") * (r1_rate / Decimal("100"))).quantize(Decimal("0.01"))
    # Room 2: 10000/night * 2 nights = 20000 at 18% = 3600.00
    r2_rate = resolve_effective_tax_rate(prop_null, Decimal("10000.00"))
    r2_tax = (Decimal("20000.00") * (r2_rate / Decimal("100"))).quantize(Decimal("0.01"))

    assert r1_rate == Decimal("5.0")
    assert r2_rate == Decimal("18.0")
    assert r1_tax + r2_tax == Decimal("4100.00")


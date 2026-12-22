import os

os.environ.setdefault("DB_USER", "test_user")
os.environ.setdefault("DB_PASSWORD", "test_pass")
os.environ.setdefault("JWT_SECRET_KEY", "test_secret_key_for_pytest_only_32_chars_min")

from datetime import date, timedelta
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Property, RatePlan, RoomType

_CI = (date.today() + timedelta(days=1)).isoformat()
_CO = (date.today() + timedelta(days=3)).isoformat()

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
        f"/api/booking-engine/availability?property_id={prop_id}&check_in={_CI}&check_out={_CO}&adults=2&children=0"
    )
    assert res_avail.status_code == 200
    assert res_avail.json()[0]["available_rooms"] == 2
    assert Decimal(res_avail.json()[0]["rate_plans"][0]["total_room_price"]) == Decimal("10000.00")

    # 4. Create booking for 2 rooms
    payload = {
        "property_id": prop_id,
        "room_type_id": room_id,
        "rate_plan_id": plan_id,
        "check_in": _CI,
        "check_out": _CO,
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
        f"/api/booking-engine/availability?property_id={prop_id}&check_in={_CI}&check_out={_CO}"
    )
    assert res1.status_code == 200
    assert res1.json()[0]["available_rooms"] == 2

    # 2. Update DailyInventory directly -> must be reflected immediately (not cached)
    with TestingSessionLocal() as db:
        inv = (
            db.query(DailyInventory)
            .filter(DailyInventory.room_type_id == room_id, DailyInventory.stay_date == date.fromisoformat(_CI))
            .first()
        )
        if inv is None:
            db.add(DailyInventory(room_type_id=room_id, stay_date=date.fromisoformat(_CI), available_rooms=1))
        else:
            inv.available_rooms = 1
        db.commit()

    res2 = client.get(
        f"/api/booking-engine/availability?property_id={prop_id}&check_in={_CI}&check_out={_CO}"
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
        f"/api/booking-engine/availability?property_id={prop_id}&check_in={_CI}&check_out={_CO}"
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
        "check_in": _CI,
        "check_out": _CO,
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

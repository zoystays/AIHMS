"""Tests for Multi-Property Hotel Ownership, single-form reuse, independent approval, and strict isolation."""

import os
import sys
import unittest
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.requests import Request
from starlette.responses import Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SESSION_SECRET", "test-secret-for-multi-property-ownership-only")

from app.database import Base
from app.models import AuthSession, HotelOwnership, Property, User
from app.routers.auth import hotel_owner_login
from app.routers.hotel_admin import (
    check_owner_onboard_entry_status,
    clear_owner_onboard_entry,
    issue_owner_onboard_entry,
    owner_dashboard,
    owner_list_properties,
    owner_onboard_additional_property,
)
from app.routers.public_onboarding import submit_public_onboarding
from app.routers.super_admin import update_hotel_approval
from app.schemas import HotelApprovalUpdateRequest, LoginRequest, OnboardPropertyRequest
from app.security import (
    ONBOARD_ENTRY_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    create_access_session,
    get_property_approval_status,
)


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    cookie_header = "; ".join(f"{k}={v}" for k, v in (cookies or {}).items())
    headers = [(b"cookie", cookie_header.encode("latin-1"))] if cookie_header else []
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
    }
    return Request(scope)


def _build_onboarding_payload(hotel_name: str, city: str = "Jaipur", with_owner: bool = True, owner_email: str = "owner_a@example.com") -> OnboardPropertyRequest:
    data: dict = {
        "hotel_name": hotel_name,
        "category": "Hotel",
        "country_code": "IN",
        "address": "12 Palace Road",
        "city": city,
        "state": "Rajasthan",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "mobile": "9876543210",
        "email": "desk@hotel.example.com",
        "pin_code": "302001",
        "rooms": [
            {
                "name": "Deluxe Room",
                "num_rooms": 5,
                "max_guests": 2,
                "included_adults": 2,
                "rate_type": "EP",
                "rate": 3200,
                "rate_plans": [
                    {"rate_type_code": "EP", "rate": 3200, "meal_inclusions": "Rooms Only"}
                ],
                "extra_adult_rate": 800,
                "room_numbers": "101-105",
            }
        ],
    }
    if with_owner:
        data["owner"] = {
            "full_name": "Rajesh Sharma",
            "email": owner_email,
            "phone_number": "9876500011",
            "password": "Admin2123",
            "confirm_password": "Admin2123",
        }
    return OnboardPropertyRequest(**data)


class TestMultiPropertyOwnership(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db: Session = SessionLocal()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _create_session_ctx(self, user: User) -> tuple[Request, tuple[User, AuthSession]]:
        token, _ = create_access_session(self.db, user, remember_me=False)
        sess = self.db.scalar(
            select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.id.desc())
        )
        assert sess is not None
        return _make_request({SESSION_COOKIE_NAME: token}), (user, sess)

    def _authorize_onboard_entry(
        self, req: Request, ctx: tuple[User, AuthSession]
    ) -> Request:
        resp = Response()
        issue_owner_onboard_entry(request=req, response=resp, session_ctx=ctx)
        entry_val = ""
        for hdr_name, hdr_val in resp.raw_headers:
            if hdr_name.lower() == b"set-cookie":
                decoded = hdr_val.decode("latin-1")
                prefix = f"{ONBOARD_ENTRY_COOKIE_NAME}="
                if decoded.startswith(prefix):
                    entry_val = decoded[len(prefix):].split(";", 1)[0]
                    break
        assert entry_val, "Expected onboard entry cookie to be set"
        cookies = dict(req.cookies)
        cookies[ONBOARD_ENTRY_COOKIE_NAME] = entry_val
        return _make_request(cookies)

    def test_first_and_additional_properties_with_independent_approvals_and_isolation(self) -> None:
        # 1. First-time owner onboarding creates 1 owner + 1 pending property
        res1 = submit_public_onboarding(
            _build_onboarding_payload("Heritage Haveli One", with_owner=True, owner_email="owner_a@example.com"),
            db=self.db,
        )
        owner_a = self.db.scalar(select(User).where(User.id == res1.owner_id))
        self.assertIsNotNone(owner_a)
        assert owner_a is not None
        owner_a.must_change_password = False
        self.db.commit()

        prop1 = self.db.scalar(select(Property).where(Property.id == res1.property_id))
        assert prop1 is not None
        self.assertEqual(get_property_approval_status(self.db, prop1), "pending")
        self.assertFalse(prop1.is_active)

        # 6. Pending property cannot open operational dashboard
        req_a, ctx_a = self._create_session_ctx(owner_a)
        from app.routers.hotel_admin import _resolve_owner_property

        with self.assertRaises(HTTPException) as ctx_pending:
            _resolve_owner_property(request=req_a, property_id=prop1.id, session_ctx=ctx_a, db=self.db)
        self.assertEqual(ctx_pending.exception.status_code, 403)

        # 9. Super Admin approves Property 1 independently
        app1 = update_hotel_approval(
            prop1.id, HotelApprovalUpdateRequest(approval_status="approved"), db=self.db
        )
        self.assertEqual(app1["approval_status"], "approved")
        self.assertTrue(app1["is_active"])

        # 7. Approved property can open its own dashboard
        resolved1 = _resolve_owner_property(request=req_a, property_id=prop1.id, session_ctx=ctx_a, db=self.db)
        dash1 = owner_dashboard(property_id=prop1.id, ctx=resolved1, db=self.db)
        self.assertEqual(dash1["property"]["id"], prop1.id)

        # 2 & 4. Existing owner adds a second property without creating a duplicate owner account
        entry_req_2 = self._authorize_onboard_entry(req_a, ctx_a)
        res2 = owner_onboard_additional_property(
            _build_onboarding_payload("Lakeview Palace Two", city="Udaipur", with_owner=False),
            request=entry_req_2,
            response=Response(),
            session_ctx=ctx_a,
            db=self.db,
        )
        self.assertEqual(res2.owner_id, owner_a.id)
        owner_count = self.db.scalar(
            select(func.count()).select_from(User).where(User.email == "owner_a@example.com")
        )
        self.assertEqual(owner_count, 1)

        # 3 & 5. Owner adds a third property while second is still pending; independent approval statuses
        entry_req_3 = self._authorize_onboard_entry(req_a, ctx_a)
        res3 = owner_onboard_additional_property(
            _build_onboarding_payload("Desert Camp Three", city="Jaisalmer", with_owner=False),
            request=entry_req_3,
            response=Response(),
            session_ctx=ctx_a,
            db=self.db,
        )
        self.assertEqual(res3.owner_id, owner_a.id)

        # Super Admin rejects Property 2 only; Property 1 remains approved and Property 3 remains pending
        rej2 = update_hotel_approval(
            res2.property_id, HotelApprovalUpdateRequest(approval_status="rejected"), db=self.db
        )
        self.assertEqual(rej2["approval_status"], "rejected")
        self.assertFalse(rej2["is_active"])

        # Rejected Property 2 cannot open dashboard
        with self.assertRaises(HTTPException) as ctx_rej:
            _resolve_owner_property(request=req_a, property_id=res2.property_id, session_ctx=ctx_a, db=self.db)
        self.assertEqual(ctx_rej.exception.status_code, 403)

        # Pending Property 3 cannot open dashboard, bookings, rooms, or rates
        with self.assertRaises(HTTPException) as ctx_p3:
            _resolve_owner_property(request=req_a, property_id=res3.property_id, session_ctx=ctx_a, db=self.db)
        self.assertEqual(ctx_p3.exception.status_code, 403)

        from app.routers.bookings import _resolve_authorized_booking_property
        from app.routers.rates import get_rates_grid
        from app.routers.rooms import get_rooms_inventory

        with self.assertRaises(HTTPException) as ctx_bk3:
            _resolve_authorized_booking_property(self.db, owner_a, res3.property_id)
        self.assertEqual(ctx_bk3.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_rm3:
            get_rooms_inventory(request=req_a, property_id=res3.property_id, session_ctx=ctx_a, db=self.db)
        self.assertEqual(ctx_rm3.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx_rt3:
            get_rates_grid(request=req_a, property_id=res3.property_id, session_ctx=ctx_a, db=self.db)
        self.assertEqual(ctx_rt3.exception.status_code, 403)

        # Non-HOTEL_OWNER cannot call additional-property onboarding endpoint
        non_owner = User(
            property_id=prop1.id,
            full_name="Hotel Admin",
            username="hadm_test",
            email="hadm_test@example.com",
            password_hash="x",
            role="HOTEL_ADMIN_USER",
            account_status="active",
        )
        self.db.add(non_owner)
        self.db.flush()
        with self.assertRaises(HTTPException) as ctx_non_owner:
            owner_onboard_additional_property(
                _build_onboarding_payload("Blocked Non Owner", with_owner=False),
                request=req_a,
                response=Response(),
                session_ctx=(non_owner, ctx_a[1]),
                db=self.db,
            )
        self.assertEqual(ctx_non_owner.exception.status_code, 403)

        # Property 1 is still approved and accessible
        resolved1_again = _resolve_owner_property(
            request=req_a, property_id=prop1.id, session_ctx=ctx_a, db=self.db
        )
        self.assertEqual(resolved1_again[1].id, prop1.id)

        # Owner's Hotels list shows all 3 properties with their independent statuses
        owned_list = owner_list_properties(request=req_a, session_ctx=ctx_a, db=self.db)
        statuses_by_id = {p["property_id"]: p["approval_status"] for p in owned_list["properties"]}
        self.assertEqual(
            statuses_by_id,
            {prop1.id: "approved", res2.property_id: "rejected", res3.property_id: "pending"},
        )

        # Verify HotelOwnership rows exist for all 3 properties under owner_a
        ownership_rows = list(
            self.db.scalars(select(HotelOwnership).where(HotelOwnership.user_id == owner_a.id))
        )
        self.assertEqual(len(ownership_rows), 3)

        # 8. Owner B cannot view or access Owner A's properties
        res_b = submit_public_onboarding(
            _build_onboarding_payload("Owner B Villa", city="Goa", with_owner=True, owner_email="owner_b@example.com"),
            db=self.db,
        )
        owner_b = self.db.scalar(select(User).where(User.id == res_b.owner_id))
        assert owner_b is not None
        owner_b.must_change_password = False
        self.db.commit()
        update_hotel_approval(res_b.property_id, HotelApprovalUpdateRequest(approval_status="approved"), db=self.db)

        req_b, ctx_b = self._create_session_ctx(owner_b)
        owned_b = owner_list_properties(request=req_b, session_ctx=ctx_b, db=self.db)
        self.assertEqual([p["property_id"] for p in owned_b["properties"]], [res_b.property_id])

        with self.assertRaises(HTTPException) as ctx_cross:
            _resolve_owner_property(request=req_b, property_id=prop1.id, session_ctx=ctx_b, db=self.db)
        self.assertEqual(ctx_cross.exception.status_code, 403)

        # 10. Existing owner login returns owned_properties with approval_status
        login_res = hotel_owner_login(
            LoginRequest(identifier="owner_a@example.com", password="Admin2123"),
            _make_request(),
            Response(),
            self.db,
        )
        self.assertIsNotNone(login_res.user)
        assert login_res.user is not None
        self.assertEqual(len(login_res.user.owned_properties), 3)

    def test_onboarding_works_without_approval_status_column_and_never_emits_returning(self) -> None:
        from sqlalchemy import insert, text
        from sqlalchemy.dialects.mysql.mariadb import MariaDBDialect

        compiled_sql = str(
            insert(Property)
            .values(name="Test", city="Goa")
            .compile(dialect=MariaDBDialect())
        )
        self.assertNotIn("approval_status", compiled_sql)

        unmigrated_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        with unmigrated_engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE properties (
                    property_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL DEFAULT 1,
                    property_code VARCHAR(30) NOT NULL DEFAULT '',
                    name VARCHAR(120) NOT NULL,
                    slug VARCHAR(180) NOT NULL DEFAULT '',
                    property_type VARCHAR(40) NOT NULL DEFAULT 'hotel',
                    category VARCHAR(60) NOT NULL DEFAULT 'Hotel',
                    onboarding_status VARCHAR(20) NOT NULL DEFAULT 'completed',
                    address_line1 VARCHAR(255) NOT NULL DEFAULT '',
                    city VARCHAR(80) NOT NULL,
                    state VARCHAR(100) NOT NULL DEFAULT '',
                    postal_code VARCHAR(20) NOT NULL DEFAULT '',
                    total_rooms INTEGER NOT NULL DEFAULT 0,
                    user_initial VARCHAR(2) NOT NULL DEFAULT 'H',
                    external_hotel_id VARCHAR(100),
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            conn.execute(text("""
                CREATE TABLE hotel_settings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    property_id INTEGER NOT NULL UNIQUE,
                    address TEXT NOT NULL DEFAULT '',
                    state VARCHAR(80) NOT NULL DEFAULT '',
                    country_code VARCHAR(10) NOT NULL DEFAULT 'IN',
                    pin_code VARCHAR(20) NOT NULL DEFAULT '',
                    google_map_location VARCHAR(255) NOT NULL DEFAULT '',
                    currency VARCHAR(10) NOT NULL DEFAULT 'INR',
                    timezone VARCHAR(60) NOT NULL DEFAULT 'Asia/Kolkata',
                    latitude VARCHAR(40) NOT NULL DEFAULT '',
                    longitude VARCHAR(40) NOT NULL DEFAULT '',
                    phone VARCHAR(40) NOT NULL DEFAULT '',
                    email VARCHAR(160) NOT NULL DEFAULT '',
                    website VARCHAR(255) NOT NULL DEFAULT '',
                    google_review_link VARCHAR(255) NOT NULL DEFAULT '',
                    bank_name VARCHAR(120) NOT NULL DEFAULT '',
                    account_name VARCHAR(120) NOT NULL DEFAULT '',
                    account_no VARCHAR(60) NOT NULL DEFAULT '',
                    ifsc_code VARCHAR(30) NOT NULL DEFAULT '',
                    show_ota_breakup BOOLEAN NOT NULL DEFAULT 1,
                    delink_base_rate BOOLEAN NOT NULL DEFAULT 0,
                    whatsapp_connected BOOLEAN NOT NULL DEFAULT 0
                )
            """))
            conn.execute(text("""
                CREATE TABLE room_types (
                    room_type_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    property_id INTEGER NOT NULL,
                    code VARCHAR(50),
                    room_type_code VARCHAR(40),
                    name VARCHAR(100) NOT NULL,
                    total_rooms INTEGER,
                    total_inventory INTEGER,
                    max_guests INTEGER NOT NULL DEFAULT 2,
                    included_adults INTEGER NOT NULL DEFAULT 2,
                    extra_adult_rate INTEGER NOT NULL DEFAULT 0,
                    rack_rate NUMERIC(10, 2),
                    sort_order INTEGER DEFAULT 0
                )
            """))
            conn.execute(text("""
                CREATE TABLE physical_rooms (
                    room_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    property_id INTEGER NOT NULL,
                    room_type_id INTEGER NOT NULL,
                    floor_label VARCHAR(20),
                    room_number VARCHAR(20) NOT NULL,
                    housekeeping_status VARCHAR(20) NOT NULL DEFAULT 'clean'
                )
            """))
            conn.execute(text("""
                CREATE TABLE rate_plans (
                    rate_plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    property_id INTEGER NOT NULL,
                    room_type_id INTEGER NOT NULL,
                    code VARCHAR(50),
                    rate_plan_code VARCHAR(40),
                    label VARCHAR(120),
                    name VARCHAR(120),
                    meal_plan VARCHAR(20) CHECK (meal_plan IN ('EP','CP','MAP','AP')),
                    meal_inclusions TEXT,
                    base_rate INTEGER,
                    is_bold BOOLEAN DEFAULT 0,
                    sort_order INTEGER DEFAULT 0
                )
            """))
            conn.execute(text("""
                CREATE TABLE rate_plan_configs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rate_plan_id INTEGER NOT NULL UNIQUE,
                    colour_code VARCHAR(40) NOT NULL DEFAULT '',
                    num_meals INTEGER NOT NULL DEFAULT 1,
                    increment_amt INTEGER NOT NULL DEFAULT 0,
                    ratio NUMERIC(6, 2) NOT NULL DEFAULT 1,
                    is_selected BOOLEAN NOT NULL DEFAULT 1
                )
            """))
            conn.execute(text("""
                CREATE TABLE users (
                    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    property_id INTEGER,
                    full_name VARCHAR(120) NOT NULL,
                    username VARCHAR(80) NOT NULL UNIQUE,
                    email VARCHAR(160) NOT NULL UNIQUE,
                    phone_number VARCHAR(40) NOT NULL DEFAULT '',
                    phone VARCHAR(20) NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(30) NOT NULL DEFAULT 'HOTEL_USER',
                    permissions_json TEXT,
                    account_status VARCHAR(30) NOT NULL DEFAULT 'pending',
                    must_change_password BOOLEAN NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))

        UnmigratedSession = sessionmaker(bind=unmigrated_engine, autoflush=False, autocommit=False)
        udb = UnmigratedSession()
        try:
            payload = _build_onboarding_payload("Unmigrated Schema Resort", city="Kochi", with_owner=True, owner_email="unmigrated_owner@example.com")
            res = submit_public_onboarding(payload, db=udb)
            self.assertGreater(res.property_id, 0)
            prop = udb.scalar(select(Property).where(Property.id == res.property_id))
            assert prop is not None
            self.assertFalse(prop.is_active)
            self.assertEqual(get_property_approval_status(udb, prop), "pending")

            # Super Admin can approve and reject without approval_status column
            approved = update_hotel_approval(prop.id, HotelApprovalUpdateRequest(approval_status="approved"), db=udb)
            self.assertEqual(approved["approval_status"], "approved")
            self.assertTrue(approved["is_active"])

            rejected = update_hotel_approval(prop.id, HotelApprovalUpdateRequest(approval_status="rejected"), db=udb)
            self.assertEqual(rejected["approval_status"], "rejected")
            self.assertFalse(rejected["is_active"])
        finally:
            udb.close()
            unmigrated_engine.dispose()

    def test_context_controlled_onboard_entry_token_lifecycle(self) -> None:
        from unittest.mock import patch

        res1 = submit_public_onboarding(
            _build_onboarding_payload("Entry Owner Primary", with_owner=True, owner_email="entry_owner@example.com"),
            db=self.db,
        )
        owner = self.db.scalar(select(User).where(User.id == res1.owner_id))
        assert owner is not None
        owner.must_change_password = False
        self.db.commit()

        req, ctx = self._create_session_ctx(owner)

        # 1. Direct /hotel/onboard without Add Hotel entry authorization -> unauthorized
        status_missing = check_owner_onboard_entry_status(request=req, response=Response(), session_ctx=ctx)
        self.assertEqual(status_missing, {"authorized": False})
        with self.assertRaises(HTTPException) as missing_exc:
            owner_onboard_additional_property(
                _build_onboarding_payload("Blocked Without Entry", with_owner=False),
                request=req,
                response=Response(),
                session_ctx=ctx,
                db=self.db,
            )
        self.assertEqual(missing_exc.exception.status_code, 403)

        # 2. Issuing entry authorization allows repeated non-consuming status checks (page refresh)
        auth_req = self._authorize_onboard_entry(req, ctx)
        status_ok_1 = check_owner_onboard_entry_status(request=auth_req, response=Response(), session_ctx=ctx)
        status_ok_2 = check_owner_onboard_entry_status(request=auth_req, response=Response(), session_ctx=ctx)
        self.assertTrue(status_ok_1["authorized"])
        self.assertTrue(status_ok_2["authorized"])
        self.assertEqual(status_ok_1["owner"]["email"], "entry_owner@example.com")

        # 3. Cross-user / cross-session cannot use another owner's entry token
        res_other = submit_public_onboarding(
            _build_onboarding_payload("Other Entry Owner", with_owner=True, owner_email="other_entry@example.com"),
            db=self.db,
        )
        other_owner = self.db.scalar(select(User).where(User.id == res_other.owner_id))
        assert other_owner is not None
        other_req, other_ctx = self._create_session_ctx(other_owner)
        cross_req = _make_request({
            SESSION_COOKIE_NAME: other_req.cookies[SESSION_COOKIE_NAME],
            ONBOARD_ENTRY_COOKIE_NAME: auth_req.cookies[ONBOARD_ENTRY_COOKIE_NAME],
        })
        self.assertEqual(
            check_owner_onboard_entry_status(request=cross_req, response=Response(), session_ctx=other_ctx),
            {"authorized": False},
        )
        with self.assertRaises(HTTPException) as cross_exc:
            owner_onboard_additional_property(
                _build_onboarding_payload("Blocked Cross Session", with_owner=False),
                request=cross_req,
                response=Response(),
                session_ctx=other_ctx,
                db=self.db,
            )
        self.assertEqual(cross_exc.exception.status_code, 403)

        # 4. Submitting consumes the single-use token; replay is rejected
        submit_resp = Response()
        res2 = owner_onboard_additional_property(
            _build_onboarding_payload("Authorized Second Property", city="Pune", with_owner=False),
            request=auth_req,
            response=submit_resp,
            session_ctx=ctx,
            db=self.db,
        )
        self.assertEqual(res2.owner_id, owner.id)
        self.assertEqual(
            check_owner_onboard_entry_status(request=auth_req, response=Response(), session_ctx=ctx),
            {"authorized": False},
        )
        with self.assertRaises(HTTPException) as replay_exc:
            owner_onboard_additional_property(
                _build_onboarding_payload("Replayed Entry Token", with_owner=False),
                request=auth_req,
                response=Response(),
                session_ctx=ctx,
                db=self.db,
            )
        self.assertEqual(replay_exc.exception.status_code, 403)

        # 5. Cancel / clear revokes an active entry token
        cancel_req = self._authorize_onboard_entry(req, ctx)
        self.assertTrue(
            check_owner_onboard_entry_status(request=cancel_req, response=Response(), session_ctx=ctx)["authorized"]
        )
        clear_owner_onboard_entry(request=cancel_req, response=Response(), session_ctx=ctx)
        self.assertEqual(
            check_owner_onboard_entry_status(request=cancel_req, response=Response(), session_ctx=ctx),
            {"authorized": False},
        )
        with self.assertRaises(HTTPException) as cancelled_exc:
            owner_onboard_additional_property(
                _build_onboarding_payload("Cancelled Entry Token", with_owner=False),
                request=cancel_req,
                response=Response(),
                session_ctx=ctx,
                db=self.db,
            )
        self.assertEqual(cancelled_exc.exception.status_code, 403)

        # 6. Expired entry token is rejected
        from app.security import _ONBOARD_ENTRY_NONCES

        exp_req = self._authorize_onboard_entry(req, ctx)
        for k, (uid, jti, _exp) in list(_ONBOARD_ENTRY_NONCES.items()):
            _ONBOARD_ENTRY_NONCES[k] = (uid, jti, 0.0)
        self.assertEqual(
            check_owner_onboard_entry_status(request=exp_req, response=Response(), session_ctx=ctx),
            {"authorized": False},
        )
        with self.assertRaises(HTTPException) as expired_exc:
            owner_onboard_additional_property(
                _build_onboarding_payload("Expired Entry Token", with_owner=False),
                request=exp_req,
                response=Response(),
                session_ctx=ctx,
                db=self.db,
            )
        self.assertEqual(expired_exc.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

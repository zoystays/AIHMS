"""Unit tests for Hotel Owner My Property -> Rates Base Rate updating and strict property isolation."""

import sys
import unittest
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request
from starlette.responses import Response

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base
from app.models import Property, RatePlan, RoomType, User
from app.routers.auth import hotel_owner_login, login
from app.routers.hotel_admin import (
    BaseRateUpdateItem,
    BaseRatesUpdateRequest,
    _resolve_owner_property,
    owner_rates,
    update_owner_base_rates,
)
from app.schemas import LoginRequest
from app.security import HOTEL_OWNER_SESSION_COOKIE_NAME, get_current_session, hash_password


def _make_request(cookies: dict[str, str] | None = None) -> Request:
    headers = []
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items() if v)
        if cookie_str:
            headers.append((b"cookie", cookie_str.encode("latin-1")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "PUT",
        "scheme": "http",
        "path": "/api/hotel-admin/rates/base",
        "raw_path": b"/api/hotel-admin/rates/base",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 55555),
        "server": ("localhost", 8000),
    }
    return Request(scope)


def _extract_cookies(response: Response) -> dict[str, str]:
    jar: dict[str, str] = {}
    for raw_hdr in response.headers.getlist("set-cookie"):
        name_val = raw_hdr.split(";", 1)[0]
        if "=" in name_val:
            k, v = name_val.split("=", 1)
            jar[k.strip()] = v.strip().strip('"')
    return jar


class TestHotelBaseRatesUpdate(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionLocal()

        self.prop_a = Property(
            id=801,
            name="Owner A Resort",
            city="Goa",
            state="GA",
            slug="owner-a-resort",
            is_active=True,
        )
        self.prop_b = Property(
            id=802,
            name="Owner B Resort",
            city="Kochi",
            state="KL",
            slug="owner-b-resort",
            is_active=True,
        )
        self.db.add_all([self.prop_a, self.prop_b])
        self.db.flush()

        pw = hash_password("TestPass@123")
        self.owner_a = User(
            username="owner_a_br",
            full_name="Owner A",
            email="owner_a_br@example.com",
            phone_number="+919900001001",
            password_hash=pw,
            role="HOTEL_OWNER",
            property_id=self.prop_a.id,
            account_status="active",
        )
        self.owner_b = User(
            username="owner_b_br",
            full_name="Owner B",
            email="owner_b_br@example.com",
            phone_number="+919900001002",
            password_hash=pw,
            role="HOTEL_OWNER",
            property_id=self.prop_b.id,
            account_status="active",
        )
        self.super_admin = User(
            username="sa_br",
            full_name="SA BR",
            email="sa_br@example.com",
            phone_number="+919900001003",
            password_hash=pw,
            role="SUPER_ADMIN",
            account_status="active",
        )
        self.db.add_all([self.owner_a, self.owner_b, self.super_admin])
        self.db.flush()
        self.prop_a.owner_id = self.owner_a.id
        self.prop_b.owner_id = self.owner_b.id

        self.rt_a = RoomType(
            property_id=self.prop_a.id,
            name="Standard Room",
            code="standard-room",
            total_rooms=5,
            max_guests=2,
            rack_rate=2000,
        )
        self.rt_b = RoomType(
            property_id=self.prop_b.id,
            name="Deluxe Room",
            code="deluxe-room",
            total_rooms=5,
            max_guests=2,
            rack_rate=3000,
        )
        self.db.add_all([self.rt_a, self.rt_b])
        self.db.flush()

        self.rp_a1 = RatePlan(
            room_type_id=self.rt_a.id,
            name="Standard EP SGL",
            code="ep-sgl",
            meal_plan="EP",
            base_rate=2000,
        )
        self.rp_a2 = RatePlan(
            room_type_id=self.rt_a.id,
            name="Standard EP DBL",
            code="ep-dbl",
            meal_plan="EP",
            base_rate=2000,
        )
        self.rp_b1 = RatePlan(
            room_type_id=self.rt_b.id,
            name="Deluxe EP SGL",
            code="ep-sgl",
            meal_plan="EP",
            base_rate=3000,
        )
        self.db.add_all([self.rp_a1, self.rp_a2, self.rp_b1])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def _owner_a_ctx(self):
        resp = Response()
        hotel_owner_login(
            LoginRequest(identifier="owner_a_br", password="TestPass@123"),
            _make_request(),
            resp,
            self.db,
        )
        cookies = _extract_cookies(resp)
        req = _make_request({HOTEL_OWNER_SESSION_COOKIE_NAME: cookies[HOTEL_OWNER_SESSION_COOKIE_NAME]})
        return _resolve_owner_property(req, self.prop_a.id, get_current_session(req, self.db), self.db)

    def test_successful_base_rate_update_and_persistence(self):
        ctx = self._owner_a_ctx()
        res = update_owner_base_rates(
            BaseRatesUpdateRequest(
                updates=[
                    BaseRateUpdateItem(rate_plan_id=self.rp_a1.id, base_rate=2750),
                    BaseRateUpdateItem(rate_plan_id=self.rp_a2.id, base_rate=2750),
                ]
            ),
            ctx=ctx,
            db=self.db,
        )
        self.assertEqual(res["updated"], 2)

        rates_out = owner_rates(ctx=ctx, db=self.db)
        by_id = {r["id"]: r["base_rate"] for r in rates_out["rates"]}
        self.assertEqual(by_id[self.rp_a1.id], 2750)
        self.assertEqual(by_id[self.rp_a2.id], 2750)
        # Property B remains untouched
        self.db.refresh(self.rp_b1)
        self.assertEqual(self.rp_b1.base_rate, 3000)

    def test_invalid_negative_rate_rejected(self):
        with self.assertRaises(ValidationError):
            BaseRateUpdateItem(rate_plan_id=self.rp_a1.id, base_rate=-100)

    def test_cross_property_update_rejected(self):
        ctx = self._owner_a_ctx()
        with self.assertRaises(HTTPException) as err:
            update_owner_base_rates(
                BaseRatesUpdateRequest(
                    updates=[BaseRateUpdateItem(rate_plan_id=self.rp_b1.id, base_rate=1500)]
                ),
                ctx=ctx,
                db=self.db,
            )
        self.assertEqual(err.exception.status_code, 404)
        self.db.refresh(self.rp_b1)
        self.assertEqual(self.rp_b1.base_rate, 3000)

    def test_unauthorized_access_rejected(self):
        with self.assertRaises(HTTPException) as unauth_err:
            get_current_session(_make_request(), self.db)
        self.assertEqual(unauth_err.exception.status_code, 401)

        # Super Admin without Hotel Access Mode cannot resolve owner property
        resp = Response()
        login(LoginRequest(identifier="sa_br", password="TestPass@123"), _make_request(), resp, self.db)
        cookies = _extract_cookies(resp)
        req = _make_request(cookies)
        with self.assertRaises(HTTPException) as sa_err:
            _resolve_owner_property(req, self.prop_a.id, get_current_session(req, self.db), self.db)
        self.assertEqual(sa_err.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

"""Unit tests for database-free Super Admin Hotel Access Mode and property-level authorization."""

import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException, Response

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models import AuthSession, Property, User
from app.routers import super_admin as super_admin_router
from app.routers.hotel_admin import _resolve_owner_property
from app.routers.rates import get_rates_grid, publish_rates
from app.routers.rooms import get_rooms_inventory, save_rooms_inventory
from app.routers.super_admin import enter_hotel_access_mode, exit_hotel_access_mode
from app.schemas import PublishRatesRequest, SaveRoomsInventoryRequest
from app.security import (
    HOTEL_ACCESS_COOKIE_NAME,
    create_hotel_access_token,
    get_active_hotel_access_property_id,
    resolve_hotel_context,
)


def _make_user(user_id: int, role: str, property_id: int | None = None) -> User:
    return User(
        id=user_id,
        property_id=property_id,
        full_name=f"Test {role}",
        username=f"user_{user_id}",
        email=f"user_{user_id}@example.com",
        phone_number="",
        password_hash="hash",
        role=role,
        account_status="active",
    )


def _make_session(user_id: int, jti: str | None = None) -> AuthSession:
    return AuthSession(
        jti=jti or f"jti-{user_id}",
        user_id=user_id,
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
    )


def _make_property(prop_id: int, owner_id: int = 2, name: str = "Hotel Alpha") -> Property:
    return Property(
        id=prop_id,
        owner_id=owner_id,
        name=name,
        city="Kochi",
        user_initial="H",
        is_active=True,
    )


def _make_request(cookies: dict[str, str] | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        cookies=cookies or {},
        headers={},
        url=SimpleNamespace(scheme="http"),
        client=SimpleNamespace(host="127.0.0.1"),
    )


class TestHotelAccessModeAuthorization(unittest.TestCase):
    def test_super_admin_without_hotel_access_is_blocked(self):
        db = MagicMock()
        sa = _make_user(1, "super_admin")
        sess = _make_session(1)

        with self.assertRaises(HTTPException) as ctx:
            resolve_hotel_context(db, sa, sess, requested_property_id=None, active_property_id=None)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_signed_hotel_access_cookie_bound_to_session_jti_and_user(self):
        sa = _make_user(1, "super_admin")
        sess = _make_session(1, jti="jti-session-a")
        token, max_age = create_hotel_access_token(sa, sess, property_id=10)
        self.assertGreater(max_age, 0)

        # Valid cookie for matching user + session
        req_valid = _make_request({HOTEL_ACCESS_COOKIE_NAME: token})
        self.assertEqual(get_active_hotel_access_property_id(req_valid, sa, sess), 10)

        # Tampered cookie rejected
        req_tampered = _make_request({HOTEL_ACCESS_COOKIE_NAME: token + "tamper"})
        self.assertIsNone(get_active_hotel_access_property_id(req_tampered, sa, sess))

        # Replayed against a different AuthSession jti rejected
        other_sess = _make_session(1, jti="jti-session-b")
        self.assertIsNone(get_active_hotel_access_property_id(req_valid, sa, other_sess))

        # Replayed by a non-super_admin user rejected
        owner = _make_user(2, "hotel_owner", property_id=10)
        self.assertIsNone(get_active_hotel_access_property_id(req_valid, owner, sess))

    def test_super_admin_with_hotel_access_is_scoped_to_selected_hotel(self):
        prop_10 = _make_property(10, name="Grand Kochi")
        db = MagicMock()
        db.scalar.return_value = prop_10

        sa = _make_user(1, "super_admin")
        sess = _make_session(1)

        resolved = resolve_hotel_context(db, sa, sess, requested_property_id=None, active_property_id=10)
        self.assertEqual(resolved.id, 10)

        resolved_same = resolve_hotel_context(db, sa, sess, requested_property_id=10, active_property_id=10)
        self.assertEqual(resolved_same.id, 10)

        with self.assertRaises(HTTPException) as ctx:
            resolve_hotel_context(db, sa, sess, requested_property_id=99, active_property_id=10)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_hotel_owner_and_hotel_admin_scoped_to_assigned_property(self):
        prop_5 = _make_property(5, owner_id=2, name="Sea View")
        db = MagicMock()
        db.scalar.return_value = prop_5

        for role in ("hotel_owner", "hotel_admin"):
            user = _make_user(2, role=role, property_id=5)
            sess = _make_session(2)

            self.assertEqual(resolve_hotel_context(db, user, sess, None).id, 5)
            self.assertEqual(resolve_hotel_context(db, user, sess, 5).id, 5)

            with self.assertRaises(HTTPException) as ctx:
                resolve_hotel_context(db, user, sess, 6)
            self.assertEqual(ctx.exception.status_code, 403)

    def test_enter_and_exit_hotel_access_mode_sets_cookie_and_writes_file_audit_log(self):
        prop_12 = _make_property(12, name="Palm Resort")
        db = MagicMock()
        db.scalar.return_value = prop_12

        sa = _make_user(1, "super_admin")
        sess = _make_session(1, jti="jti-audit")

        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "audit.log"
            with patch.object(super_admin_router, "_AUDIT_LOG_PATH", log_file), patch.object(
                super_admin_router._AUDIT_LOGGER, "handlers", []
            ):
                req_enter = _make_request()
                resp_enter = Response()
                res_enter = enter_hotel_access_mode(
                    property_id=12,
                    request=req_enter,
                    response=resp_enter,
                    session_ctx=(sa, sess),
                    db=db,
                )
                self.assertTrue(res_enter["hotel_access"]["is_super_admin_hotel_mode"])
                self.assertEqual(res_enter["hotel_access"]["property_id"], 12)
                set_cookie_hdr = resp_enter.headers.get("set-cookie", "")
                self.assertIn(HOTEL_ACCESS_COOKIE_NAME, set_cookie_hdr)
                self.assertIn("HttpOnly", set_cookie_hdr)

                # No DB writes occurred
                db.add.assert_not_called()
                db.commit.assert_not_called()

                # Build valid cookie for exit
                token, _ = create_hotel_access_token(sa, sess, property_id=12)
                req_exit = _make_request({HOTEL_ACCESS_COOKIE_NAME: token})
                resp_exit = Response()
                res_exit = exit_hotel_access_mode(
                    request=req_exit,
                    response=resp_exit,
                    session_ctx=(sa, sess),
                    db=db,
                )
                self.assertIsNone(res_exit["hotel_access"])
                db.add.assert_not_called()
                db.commit.assert_not_called()

                # Close handlers before tempdir cleanup on Windows
                for h in list(super_admin_router._AUDIT_LOGGER.handlers):
                    h.close()
                    super_admin_router._AUDIT_LOGGER.removeHandler(h)

            lines = log_file.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 2)
            enter_rec = json.loads(lines[0])
            exit_rec = json.loads(lines[1])
            self.assertEqual(enter_rec["action"], "enter")
            self.assertEqual(enter_rec["property_id"], 12)
            self.assertEqual(enter_rec["super_admin_user_id"], 1)
            self.assertEqual(exit_rec["action"], "exit")
            self.assertEqual(exit_rec["property_id"], 12)

    def test_non_super_admin_cannot_enter_hotel_access_mode(self):
        db = MagicMock()
        owner = _make_user(2, "hotel_owner", property_id=5)
        sess = _make_session(2)
        req = _make_request()
        resp = Response()

        with self.assertRaises(HTTPException) as ctx:
            enter_hotel_access_mode(
                property_id=5,
                request=req,
                response=resp,
                session_ctx=(owner, sess),
                db=db,
            )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_super_admin_outside_hotel_mode_cannot_access_rooms_or_rates(self):
        db = MagicMock()
        sa = _make_user(1, "super_admin")
        sess = _make_session(1)
        req = _make_request()

        with self.assertRaises(HTTPException) as ctx1:
            get_rooms_inventory(
                request=req,
                start_date=date(2026, 12, 14),
                days=7,
                property_id=None,
                session_ctx=(sa, sess),
                db=db,
            )
        self.assertEqual(ctx1.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx2:
            save_rooms_inventory(
                payload=SaveRoomsInventoryRequest(
                    updates=[{"room_type_id": "deluxe", "stay_date": date(2026, 12, 14), "available_rooms": 3}]
                ),
                request=req,
                session_ctx=(sa, sess),
                db=db,
            )
        self.assertEqual(ctx2.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx3:
            get_rates_grid(
                request=req,
                start_date=date(2026, 12, 14),
                days=7,
                property_id=None,
                session_ctx=(sa, sess),
                db=db,
            )
        self.assertEqual(ctx3.exception.status_code, 403)

        with self.assertRaises(HTTPException) as ctx4:
            publish_rates(
                payload=PublishRatesRequest(
                    updates=[{"rate_plan_id": "cp-s", "stay_date": date(2026, 12, 14), "rate": 2000}]
                ),
                request=req,
                session_ctx=(sa, sess),
                db=db,
            )
        self.assertEqual(ctx4.exception.status_code, 403)

    def test_hotel_admin_resolver_rejects_staff_and_unscoped_super_admin(self):
        db = MagicMock()
        req = _make_request()

        staff = _make_user(3, "staff", property_id=5)
        staff_sess = _make_session(3)
        with self.assertRaises(HTTPException) as ctx1:
            _resolve_owner_property(request=req, property_id=None, session_ctx=(staff, staff_sess), db=db)
        self.assertEqual(ctx1.exception.status_code, 403)

        sa = _make_user(1, "super_admin")
        sa_sess = _make_session(1)
        with self.assertRaises(HTTPException) as ctx2:
            _resolve_owner_property(request=req, property_id=None, session_ctx=(sa, sa_sess), db=db)
        self.assertEqual(ctx2.exception.status_code, 403)

    def test_super_admin_accesses_multiple_properties_including_pending_and_exits(self):
        sa = _make_user(1, "SUPER_ADMIN")
        sa_sess = _make_session(1, jti="jti-sa-multi")
        props = {
            101: _make_property(101, owner_id=12, name="Cape Vista"),
            103: _make_property(103, owner_id=13, name="Royal Palm"),
            117: Property(
                id=117,
                owner_id=24,
                name="Sea Crown Hotel",
                city="Kochi",
                is_active=False,
                onboarding_status="completed",
            ),
        }

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            audit_path = Path(tmpdir) / "sa_multi.log"
            for pid, expected_name in ((101, "Cape Vista"), (103, "Royal Palm"), (117, "Sea Crown Hotel")):
                db = MagicMock()
                db.scalar.return_value = props[pid]
                req = _make_request()
                resp = Response()
                with patch.object(super_admin_router, "_AUDIT_LOG_PATH", audit_path):
                    enter_out = enter_hotel_access_mode(
                        property_id=pid,
                        request=req,
                        response=resp,
                        session_ctx=(sa, sa_sess),
                        db=db,
                    )
                self.assertEqual(enter_out["hotel_access"]["property_id"], pid)
                self.assertEqual(enter_out["hotel_access"]["property_name"], expected_name)
                token = resp.headers["set-cookie"].split(f"{HOTEL_ACCESS_COOKIE_NAME}=", 1)[1].split(";", 1)[0]
                scoped_req = _make_request({HOTEL_ACCESS_COOKIE_NAME: token})
                resolved_user, resolved_prop = _resolve_owner_property(
                    request=scoped_req, property_id=None, session_ctx=(sa, sa_sess), db=db
                )
                self.assertEqual(resolved_user.id, sa.id)
                self.assertEqual(resolved_prop.id, pid)

                # Mismatched explicit property_id (e.g. stale owner selection) still rejected with 403
                other_pid = 103 if pid != 103 else 101
                with self.assertRaises(HTTPException) as ctx_mismatch:
                    _resolve_owner_property(
                        request=scoped_req, property_id=other_pid, session_ctx=(sa, sa_sess), db=db
                    )
                self.assertEqual(ctx_mismatch.exception.status_code, 403)

                with patch.object(super_admin_router, "_AUDIT_LOG_PATH", audit_path):
                    exit_out = exit_hotel_access_mode(
                        request=scoped_req, response=Response(), session_ctx=(sa, sa_sess), db=db
                    )
                self.assertEqual(exit_out["message"], "Returned to Super Admin mode.")


if __name__ == "__main__":
    unittest.main()

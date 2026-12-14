import base64
import io
import json
import sys
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.services import aiosell


class TestAiosellIntegration(unittest.TestCase):
    def test_group_contiguous_date_ranges(self):
        dates = [
            date(2027, 6, 15),
            date(2027, 6, 16),
            date(2027, 6, 18),
            date(2027, 6, 16),
        ]
        self.assertEqual(
            aiosell.group_contiguous_date_ranges(dates),
            [
                (date(2027, 6, 15), date(2027, 6, 16)),
                (date(2027, 6, 18), date(2027, 6, 18)),
            ],
        )

    def test_payload_builders(self):
        ranges = [(date(2027, 6, 15), date(2027, 6, 16))]

        rates_payload = aiosell.build_rates_update_payload(
            hotel_code="sandbox-pms",
            date_ranges=ranges,
            rate_items=[{"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1749.0}],
        )
        self.assertEqual(
            rates_payload,
            {
                "hotelCode": "sandbox-pms",
                "updates": [
                    {
                        "startDate": "2027-06-15",
                        "endDate": "2027-06-16",
                        "rates": [
                            {
                                "roomCode": "executive",
                                "rate": 1749.0,
                                "rateplanCode": "executive-s-cp",
                            }
                        ],
                    }
                ],
            },
        )

        inv_payload = aiosell.build_inventory_push_payload(
            hotel_code="sandbox-pms",
            date_ranges=ranges,
            room_items=[{"room_code": "executive", "available": 10}],
        )
        self.assertEqual(
            inv_payload,
            {
                "hotelCode": "sandbox-pms",
                "updates": [
                    {
                        "startDate": "2027-06-15",
                        "endDate": "2027-06-16",
                        "rooms": [{"roomCode": "executive", "available": 10}],
                    }
                ],
            },
        )

        rate_rest_payload = aiosell.build_rate_restrictions_payload(
            hotel_code="sandbox-pms",
            to_channels=["Booking.com"],
            date_ranges=ranges,
            rate_items=[
                {
                    "room_code": "executive",
                    "rateplan_code": "executive-s-cp",
                    "restrictions": {"stopSell": True, "minimumStay": 2},
                }
            ],
        )
        self.assertEqual(rate_rest_payload["hotelCode"], "sandbox-pms")
        self.assertEqual(rate_rest_payload["toChannels"], ["Booking.com"])
        self.assertEqual(
            rate_rest_payload["updates"][0]["rates"][0]["roomCode"], "executive"
        )
        self.assertEqual(
            rate_rest_payload["updates"][0]["rates"][0]["rateplanCode"], "executive-s-cp"
        )
        self.assertTrue(
            rate_rest_payload["updates"][0]["rates"][0]["restrictions"]["stopSell"]
        )

        inv_rest_payload = aiosell.build_inventory_restrictions_payload(
            hotel_code="sandbox-pms",
            to_channels=["Expedia"],
            date_ranges=ranges,
            room_items=[{"room_code": "executive", "restrictions": {"stopSell": True}}],
        )
        self.assertEqual(inv_rest_payload["hotelCode"], "sandbox-pms")
        self.assertEqual(inv_rest_payload["toChannels"], ["Expedia"])
        self.assertEqual(
            inv_rest_payload["updates"][0]["rooms"][0]["roomCode"], "executive"
        )
        self.assertTrue(
            inv_rest_payload["updates"][0]["rooms"][0]["restrictions"]["stopSell"]
        )

    def test_missing_credentials_never_calls_external_api(self):
        with (
            patch.object(settings, "aiosell_api_username", ""),
            patch.object(settings, "aiosell_api_password", ""),
            patch.object(settings, "aiosell_hotel_code", ""),
            patch("urllib.request.urlopen") as mock_urlopen,
        ):
            for res in (
                aiosell.push_rates_update(
                    target_dates=[date(2027, 6, 15)],
                    rate_items=[
                        {"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1749}
                    ],
                ),
                aiosell.push_inventory_update(
                    target_dates=[date(2027, 6, 15)],
                    room_items=[{"room_code": "executive", "available": 5}],
                ),
                aiosell.push_rate_restrictions(
                    to_channels=["Booking.com"],
                    target_dates=[date(2027, 6, 15)],
                    rate_items=[
                        {
                            "room_code": "executive",
                            "rateplan_code": "executive-s-cp",
                            "restrictions": {"stopSell": True},
                        }
                    ],
                ),
                aiosell.push_inventory_restrictions(
                    to_channels=["Booking.com"],
                    target_dates=[date(2027, 6, 15)],
                    room_items=[
                        {"room_code": "executive", "restrictions": {"stopSell": True}}
                    ],
                ),
                aiosell.push_dated_rates_updates(
                    updates_by_date={
                        date(2027, 6, 15): [
                            {"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1749}
                        ]
                    }
                ),
                aiosell.push_dated_inventory_updates(
                    updates_by_date={
                        date(2027, 6, 15): [{"room_code": "executive", "available": 5}]
                    }
                ),
            ):
                self.assertTrue(res["skipped"])
                self.assertFalse(res["pushed"])

            mock_urlopen.assert_not_called()

    def _mock_response(self, body_dict: dict, status: int = 200):
        resp = MagicMock()
        resp.status = status
        resp.read.return_value = json.dumps(body_dict).encode("utf-8")
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        return resp

    def test_all_four_push_functions_with_mocked_urlopen(self):
        expected_auth = (
            "Basic " + base64.b64encode(b"apiuser:apipass").decode("ascii")
        )
        with (
            patch.object(settings, "aiosell_base_url", "https://live.aiosell.com/api/v2/cm"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch.object(settings, "aiosell_api_username", "apiuser"),
            patch.object(settings, "aiosell_api_password", "apipass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_room_map", "{}"),
            patch.object(settings, "aiosell_rateplan_map", "{}"),
            patch("urllib.request.urlopen") as mock_urlopen,
        ):
            mock_urlopen.return_value = self._mock_response(
                {"success": True, "message": "Request Received Successfully"}
            )

            r1 = aiosell.push_rates_update(
                target_dates=[date(2027, 6, 15)],
                rate_items=[{"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1749}],
            )
            req1 = mock_urlopen.call_args_list[-1].args[0]
            self.assertEqual(
                req1.full_url,
                "https://live.aiosell.com/api/v2/cm/update-rates/sample-pms",
            )
            self.assertEqual(req1.get_header("Authorization"), expected_auth)
            body1 = json.loads(req1.data.decode("utf-8"))
            self.assertEqual(body1["hotelCode"], "sandbox-pms")
            self.assertEqual(body1["updates"][0]["rates"][0]["roomCode"], "executive")
            self.assertEqual(body1["updates"][0]["rates"][0]["rateplanCode"], "executive-s-cp")
            self.assertTrue(r1["pushed"])

            r2 = aiosell.push_inventory_update(
                target_dates=[date(2027, 6, 15)],
                room_items=[{"room_code": "executive", "available": 10}],
            )
            req2 = mock_urlopen.call_args_list[-1].args[0]
            self.assertEqual(
                req2.full_url,
                "https://live.aiosell.com/api/v2/cm/update/sample-pms",
            )
            self.assertEqual(req2.get_header("Authorization"), expected_auth)
            body2 = json.loads(req2.data.decode("utf-8"))
            self.assertEqual(body2["updates"][0]["rooms"][0]["roomCode"], "executive")
            self.assertEqual(body2["updates"][0]["rooms"][0]["available"], 10)
            self.assertTrue(r2["pushed"])

            r3 = aiosell.push_rate_restrictions(
                to_channels=["Booking.com"],
                target_dates=[date(2027, 6, 15)],
                rate_items=[
                    {
                        "room_code": "executive",
                        "rateplan_code": "executive-s-cp",
                        "restrictions": {"stopSell": True},
                    }
                ],
            )
            req3 = mock_urlopen.call_args_list[-1].args[0]
            self.assertEqual(
                req3.full_url,
                "https://live.aiosell.com/api/v2/cm/update-rates/sample-pms",
            )
            body3 = json.loads(req3.data.decode("utf-8"))
            self.assertEqual(body3["updates"][0]["rates"][0]["roomCode"], "executive")
            self.assertEqual(body3["updates"][0]["rates"][0]["rateplanCode"], "executive-s-cp")
            self.assertTrue(r3["pushed"])

            r4 = aiosell.push_inventory_restrictions(
                to_channels=["Booking.com"],
                target_dates=[date(2027, 6, 15)],
                room_items=[{"room_code": "executive", "restrictions": {"stopSell": True}}],
            )
            req4 = mock_urlopen.call_args_list[-1].args[0]
            self.assertEqual(
                req4.full_url,
                "https://live.aiosell.com/api/v2/cm/update/sample-pms",
            )
            body4 = json.loads(req4.data.decode("utf-8"))
            self.assertEqual(body4["updates"][0]["rooms"][0]["roomCode"], "executive")
            self.assertTrue(r4["pushed"])

    def test_error_handling_http_url_timeout_invalid_json_and_success_false(self):
        with (
            patch.object(settings, "aiosell_base_url", "https://live.aiosell.com/api/v2/cm"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch.object(settings, "aiosell_api_username", "apiuser"),
            patch.object(settings, "aiosell_api_password", "apipass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_room_map", "{}"),
            patch.object(settings, "aiosell_rateplan_map", "{}"),
        ):
            http_err = urllib.error.HTTPError(
                url="https://live.aiosell.com/api/v2/cm/update-rates/sample-pms",
                code=502,
                msg="Bad Gateway",
                hdrs=None,
                fp=io.BytesIO(b'{"error":"bad gateway"}'),
            )
            with patch("urllib.request.urlopen", side_effect=http_err):
                res = aiosell.push_rates_update(
                    target_dates=[date(2027, 6, 15)],
                    rate_items=[{"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1000}],
                )
                self.assertFalse(res["pushed"])
                self.assertEqual(res["status_code"], 502)

            with patch(
                "urllib.request.urlopen",
                side_effect=urllib.error.URLError("connection refused"),
            ):
                res = aiosell.push_inventory_update(
                    target_dates=[date(2027, 6, 15)],
                    room_items=[{"room_code": "executive", "available": 2}],
                )
                self.assertFalse(res["pushed"])
                self.assertIn("connection refused", res["message"])

            with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
                res = aiosell.push_inventory_update(
                    target_dates=[date(2027, 6, 15)],
                    room_items=[{"room_code": "executive", "available": 2}],
                )
                self.assertFalse(res["pushed"])
                self.assertIn("timed out", res["message"].lower())

            bad_json_resp = MagicMock()
            bad_json_resp.status = 200
            bad_json_resp.read.return_value = b"not-json"
            bad_json_resp.__enter__.return_value = bad_json_resp
            bad_json_resp.__exit__.return_value = False
            with patch("urllib.request.urlopen", return_value=bad_json_resp):
                res = aiosell.push_rates_update(
                    target_dates=[date(2027, 6, 15)],
                    rate_items=[{"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1000}],
                )
                self.assertFalse(res["pushed"])

            with patch(
                "urllib.request.urlopen",
                return_value=self._mock_response(
                    {"success": False, "message": "Invalid hotelCode"}
                ),
            ):
                res = aiosell.push_rates_update(
                    target_dates=[date(2027, 6, 15)],
                    rate_items=[{"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1000}],
                )
                self.assertFalse(res["pushed"])
                self.assertIn("Invalid hotelCode", res["message"])

    def test_http_200_warnings_detection(self):
        with (
            patch.object(settings, "aiosell_base_url", "https://live.aiosell.com/api/v2/cm"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch.object(settings, "aiosell_api_username", "apiuser"),
            patch.object(settings, "aiosell_api_password", "apipass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_room_map", "{}"),
            patch.object(settings, "aiosell_rateplan_map", "{}"),
        ):
            with patch(
                "urllib.request.urlopen",
                return_value=self._mock_response(
                    {"success": True, "message": "Rates Updated Successfully"}
                ),
            ):
                res = aiosell.push_rates_update(
                    target_dates=[date(2027, 6, 15)],
                    rate_items=[{"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1500}],
                )
                self.assertTrue(res["pushed"])
                self.assertFalse(res["has_warnings"])
                self.assertEqual(res["warnings"], [])

            with patch(
                "urllib.request.urlopen",
                return_value=self._mock_response(
                    {
                        "success": True,
                        "warnings": ["INVALID_ROOM_CODE : deluxe"],
                        "message": "Request Received Successfully",
                    }
                ),
            ):
                res = aiosell.push_inventory_update(
                    target_dates=[date(2027, 6, 15)],
                    room_items=[{"room_code": "deluxe", "available": 2}],
                )
                self.assertFalse(res["pushed"])
                self.assertTrue(res["has_warnings"])
                self.assertIn("INVALID_ROOM_CODE : deluxe", res["warnings"])
                self.assertIn("INVALID_ROOM_CODE", res["message"])
                self.assertEqual(res["response"]["warnings"], ["INVALID_ROOM_CODE : deluxe"])

            with patch(
                "urllib.request.urlopen",
                return_value=self._mock_response(
                    {
                        "success": True,
                        "warnings": ["INVALID_RATEPLAN_CODE : cp-s"],
                        "message": "Request Received Successfully",
                    }
                ),
            ):
                res = aiosell.push_rates_update(
                    target_dates=[date(2027, 6, 15)],
                    rate_items=[{"room_code": "deluxe", "rateplan_code": "cp-s", "rate": 1500}],
                )
                self.assertFalse(res["pushed"])
                self.assertTrue(res["has_warnings"])
                self.assertIn("INVALID_RATEPLAN_CODE : cp-s", res["warnings"])

    def test_dated_rates_and_inventory_pushes(self):
        with (
            patch.object(settings, "aiosell_base_url", "https://live.aiosell.com/api/v2/cm"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch.object(settings, "aiosell_api_username", "apiuser"),
            patch.object(settings, "aiosell_api_password", "apipass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_room_map", "{}"),
            patch.object(settings, "aiosell_rateplan_map", "{}"),
            patch("urllib.request.urlopen") as mock_urlopen,
        ):
            mock_urlopen.return_value = self._mock_response(
                {"success": True, "message": "Request Received Successfully"}
            )
            r_res = aiosell.push_dated_rates_updates(
                updates_by_date={
                    date(2026, 12, 20): [
                        {"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 1749}
                    ]
                }
            )
            self.assertTrue(r_res["pushed"])
            req_r = mock_urlopen.call_args_list[-1].args[0]
            body_r = json.loads(req_r.data.decode("utf-8"))
            self.assertEqual(body_r["hotelCode"], "sandbox-pms")
            self.assertEqual(body_r["updates"][0]["rates"][0]["rate"], 1749.0)

            i_res = aiosell.push_dated_inventory_updates(
                updates_by_date={
                    date(2026, 12, 20): [{"room_code": "executive", "available": 10}]
                }
            )
            self.assertTrue(i_res["pushed"])
            req_i = mock_urlopen.call_args_list[-1].args[0]
            body_i = json.loads(req_i.data.decode("utf-8"))
            self.assertEqual(body_i["updates"][0]["rooms"][0]["available"], 10)

    def test_code_mapping_from_settings(self):
        with (
            patch.object(settings, "aiosell_base_url", "https://live.aiosell.com/api/v2/cm"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch.object(settings, "aiosell_api_username", "apiuser"),
            patch.object(settings, "aiosell_api_password", "apipass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_room_map", '{"deluxe": "executive"}'),
            patch.object(settings, "aiosell_rateplan_map", '{"cp-s": "executive-s-cp"}'),
            patch("urllib.request.urlopen") as mock_urlopen,
        ):
            mock_urlopen.return_value = self._mock_response(
                {"success": True, "message": "Request Received Successfully"}
            )
            res = aiosell.push_dated_rates_updates(
                updates_by_date={
                    date(2027, 8, 15): [
                        {"room_code": "deluxe", "rateplan_code": "cp-s", "rate": 1700}
                    ]
                }
            )
            self.assertTrue(res["pushed"])
            req = mock_urlopen.call_args_list[-1].args[0]
            body = json.loads(req.data.decode("utf-8"))
            self.assertEqual(body["updates"][0]["rates"][0]["roomCode"], "executive")
            self.assertEqual(body["updates"][0]["rates"][0]["rateplanCode"], "executive-s-cp")

    def test_fetch_aiosell_reservations_read_only_helper(self):
        with (
            patch.object(settings, "aiosell_base_url", "https://live.aiosell.com/api/v2/cm"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch.object(settings, "aiosell_api_username", "apiuser"),
            patch.object(settings, "aiosell_api_password", "apipass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_room_map", '{"deluxe": "executive"}'),
            patch.object(settings, "aiosell_rateplan_map", '{"cp-s": "executive-s-cp"}'),
            patch("urllib.request.urlopen") as mock_urlopen,
        ):
            mock_urlopen.return_value = self._mock_response(
                {
                    "reservations": [
                        {
                            "action": "book",
                            "hotelCode": "sandbox-pms",
                            "channel": "Booking.com",
                            "bookingId": "OTA-999",
                            "checkin": "2027-08-15",
                            "checkout": "2027-08-17",
                            "pah": True,
                            "amount": {"amountBeforeTax": 3000, "tax": 360, "amountAfterTax": 3360},
                            "guest": {
                                "firstName": "Jane",
                                "lastName": "Doe",
                                "email": "jane@example.com",
                                "phone": "9999999999",
                                "address": {
                                    "line1": "12 Park Rd",
                                    "city": "Chennai",
                                    "state": "TN",
                                    "country": "India",
                                    "zipCode": "600001",
                                },
                            },
                            "rooms": [{"roomCode": "executive", "rateplanCode": "executive-s-cp"}],
                        }
                    ]
                }
            )
            res = aiosell.fetch_aiosell_reservations(
                start_date=date(2027, 8, 15), end_date=date(2027, 8, 17)
            )
            self.assertTrue(res["pushed"])
            self.assertEqual(len(res["reservations"]), 1)
            item = res["reservations"][0]
            self.assertEqual(item["booking_id"], "OTA-999")
            self.assertEqual(item["room_code"], "deluxe")
            self.assertEqual(item["rateplan_code"], "cp-s")
            self.assertEqual(item["city"], "Chennai")
            self.assertEqual(item["payment_mode"], "Postpaid")

    def test_ssl_verified_context_passed_to_urlopen(self):
        with (
            patch.object(settings, "aiosell_api_username", "user"),
            patch.object(settings, "aiosell_api_password", "pass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch("urllib.request.urlopen") as mock_open,
        ):
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.read.return_value = json.dumps({"success": True, "message": "OK"}).encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_open.return_value = mock_resp

            res = aiosell.push_dated_inventory_updates(
                updates_by_date={date(2027, 9, 1): [{"room_code": "executive", "available": 4}]}
            )
            self.assertTrue(res["pushed"])
            ctx = mock_open.call_args.kwargs.get("context")
            self.assertIsNotNone(ctx)
            self.assertTrue(ctx.check_hostname)
            import ssl
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)

    def test_property_specific_hotel_code_and_fallback(self):
        with (
            patch.object(settings, "aiosell_api_username", "user"),
            patch.object(settings, "aiosell_api_password", "pass"),
            patch.object(settings, "aiosell_hotel_code", ""),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch("urllib.request.urlopen") as mock_open,
        ):
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.read.return_value = json.dumps({"success": True, "message": "OK"}).encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_open.return_value = mock_resp

            # Works with explicit property external_hotel_id even when global AIOSELL_HOTEL_CODE is empty
            res = aiosell.push_dated_rates_updates(
                updates_by_date={
                    date(2027, 9, 1): [{"room_code": "executive", "rateplan_code": "executive-s-cp", "rate": 2100}]
                },
                hotel_code="sandbox-pms",
            )
            self.assertTrue(res["pushed"])
            req = mock_open.call_args.args[0]
            sent_body = json.loads(req.data.decode("utf-8"))
            self.assertEqual(sent_body["hotelCode"], "sandbox-pms")

            # Falls back to global AIOSELL_HOTEL_CODE when hotel_code is None
            with patch.object(settings, "aiosell_hotel_code", "global-hotel"):
                aiosell.push_dated_inventory_updates(
                    updates_by_date={date(2027, 9, 1): [{"room_code": "suite", "available": 2}]},
                    hotel_code=None,
                )
                req2 = mock_open.call_args.args[0]
                sent_body2 = json.loads(req2.data.decode("utf-8"))
                self.assertEqual(sent_body2["hotelCode"], "global-hotel")

    def test_room_specific_rateplan_mapping_and_backward_compatibility(self):
        with (
            patch.object(
                settings,
                "aiosell_room_map",
                json.dumps({"deluxe-room": "executive", "super-deluxe": "suite"}),
            ),
            patch.object(
                settings,
                "aiosell_rateplan_map",
                json.dumps(
                    {
                        "deluxe-room:cp-s": "executive-s-cp",
                        "super-deluxe|cp-s": "suite-s-cp",
                        "ep-s": "legacy-s-ep",
                    }
                ),
            ),
            patch.object(settings, "aiosell_api_username", "user"),
            patch.object(settings, "aiosell_api_password", "pass"),
            patch.object(settings, "aiosell_hotel_code", "sandbox-pms"),
            patch.object(settings, "aiosell_partner_id", "sample-pms"),
            patch("urllib.request.urlopen") as mock_open,
        ):
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.read.return_value = json.dumps({"success": True, "message": "OK"}).encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_open.return_value = mock_resp

            aiosell.push_dated_rates_updates(
                updates_by_date={
                    date(2027, 9, 1): [
                        {"room_code": "deluxe-room", "rateplan_code": "cp-s", "rate": 2200},
                        {"room_code": "super-deluxe", "rateplan_code": "cp-s", "rate": 3200},
                        {"room_code": "deluxe-room", "rateplan_code": "ep-s", "rate": 1800},
                    ]
                }
            )
            req = mock_open.call_args.args[0]
            sent = json.loads(req.data.decode("utf-8"))
            rates = sent["updates"][0]["rates"]
            self.assertEqual(rates[0], {"roomCode": "executive", "rate": 2200.0, "rateplanCode": "executive-s-cp"})
            self.assertEqual(rates[1], {"roomCode": "suite", "rate": 3200.0, "rateplanCode": "suite-s-cp"})
            self.assertEqual(rates[2], {"roomCode": "executive", "rate": 1800.0, "rateplanCode": "legacy-s-ep"})

    def test_sandbox_property_guard_blocks_other_properties(self):
        with patch.dict(
            "os.environ",
            {"AIOSELL_ALLOWED_PROPERTY_IDS": "101,108"},
            clear=True,
        ):
            self.assertIsNone(aiosell.check_sandbox_property_guard(101))
            self.assertIsNone(aiosell.check_sandbox_property_guard(108))

            blocked = aiosell.check_sandbox_property_guard(107)

            self.assertIsNotNone(blocked)
            self.assertFalse(blocked["pushed"])
            self.assertTrue(blocked["skipped"])
            self.assertTrue(blocked["blocked_by_sandbox_guard"])


if __name__ == "__main__":
    unittest.main()
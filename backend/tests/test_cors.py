"""Unit tests for FastAPI CORS configuration and preflight handling."""

import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings, settings
from app.main import app


def _run_coro(coro):
    """Drive an in-memory ASGI coroutine without creating an OS socketpair self-pipe."""
    try:
        while True:
            coro.send(None)
    except StopIteration as exc:
        return exc.value


async def _send_asgi_request(method: str, path: str, headers: dict[str, str]) -> tuple[int, dict[str, str]]:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in headers.items()],
        "client": ("127.0.0.1", 12345),
        "server": ("api.aihms.co.in", 443),
    }
    status_code = 0
    resp_headers: dict[str, str] = {}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        nonlocal status_code, resp_headers
        if message["type"] == "http.response.start":
            status_code = message["status"]
            resp_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in message.get("headers", [])
            }

    await app(scope, receive, send)
    return status_code, resp_headers


class TestCorsConfiguration(unittest.TestCase):
    def test_cors_origins_include_production_and_dev_without_wildcard(self):
        origins = settings.cors_origin_list
        self.assertIn("https://extranet.aihms.co.in", origins)
        self.assertIn("http://localhost:5173", origins)
        self.assertIn("http://127.0.0.1:5173", origins)
        self.assertIn("http://localhost:5174", origins)
        self.assertIn("http://127.0.0.1:5174", origins)
        self.assertNotIn("*", origins)

    def test_cors_strips_trailing_slash_and_ignores_wildcard(self):
        custom = Settings(
            db_user="u",
            db_password="p",
            jwt_secret_key="x" * 32,
            cors_origins="https://extranet.aihms.co.in/, *, http://localhost:5173/",
        )
        self.assertEqual(
            custom.cors_origin_list,
            ["https://extranet.aihms.co.in", "http://localhost:5173"],
        )

    def test_options_preflight_allows_production_extranet_origin(self):
        status_code, headers = _run_coro(
            _send_asgi_request(
                "OPTIONS",
                "/api/auth/login",
                {
                    "origin": "https://extranet.aihms.co.in",
                    "access-control-request-method": "POST",
                    "access-control-request-headers": "content-type",
                },
            )
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(headers.get("access-control-allow-origin"), "https://extranet.aihms.co.in")
        self.assertEqual(headers.get("access-control-allow-credentials"), "true")

    def test_disallowed_origin_does_not_receive_allow_origin(self):
        status_code, headers = _run_coro(
            _send_asgi_request(
                "OPTIONS",
                "/api/auth/login",
                {
                    "origin": "https://evil.example.com",
                    "access-control-request-method": "POST",
                },
            )
        )
        self.assertEqual(status_code, 400)
        self.assertNotIn("access-control-allow-origin", headers)


if __name__ == "__main__":
    unittest.main()

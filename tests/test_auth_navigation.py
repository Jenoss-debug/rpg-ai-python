import asyncio
import os
import unittest

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-session-secret")

from serverFastApi import gerer_erreur_http
from starlette.exceptions import HTTPException
from starlette.requests import Request


class AuthNavigationTests(unittest.TestCase):
    def request(self, accept: str) -> Request:
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/espace-prive",
            "raw_path": b"/espace-prive",
            "query_string": b"",
            "headers": [(b"accept", accept.encode())],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        })

    def test_expired_session_redirects_html_navigation_to_home(self):
        response = asyncio.run(
            gerer_erreur_http(
                self.request("text/html"),
                HTTPException(
                    status_code=401,
                    detail="Authentification requise.",
                ),
            )
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/")

    def test_unauthenticated_json_request_keeps_401_response(self):
        response = asyncio.run(
            gerer_erreur_http(
                self.request("application/json"),
                HTTPException(
                    status_code=401,
                    detail="Authentification requise.",
                ),
            )
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.body,
            b'{"detail":"Authentification requise."}',
        )


if __name__ == "__main__":
    unittest.main()

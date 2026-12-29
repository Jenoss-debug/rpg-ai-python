import asyncio
import os
import re
import unittest
from types import SimpleNamespace

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-session-secret")

from serverFastApi import gerer_erreur_http
from routers.templates import templates
from starlette.exceptions import HTTPException
from starlette.requests import Request


class AuthNavigationTests(unittest.TestCase):
    def test_admin_navigation_uses_requested_order_and_labels(self):
        rendered = templates.env.get_template("base.html").render(
            utilisateur=SimpleNamespace(role="admin"),
            peut_preparer_itineraires=True,
        )
        navigation = rendered.split(
            '<nav class="site-nav" id="primary-navigation"', 1
        )[1].split("</nav>", 1)[0]
        liens = re.findall(r'<a href="([^"]+)">([^<]+)</a>', navigation)

        self.assertEqual(
            liens,
            [
                ("/", "Accueil"),
                ("/admin", "Administration"),
                ("/admin/joueurs", "Joueurs"),
                ("/admin/personnages", "Personnages"),
                ("/admin/coursiers", "Coursiers"),
                ("/clients", "Clients"),
                ("/commandes", "Commandes"),
                ("/trajets", "Trajets"),
                ("/admin/missions", "Missions"),
                ("/admin/annonces", "Annonces"),
                ("/admin/delits", "Délits"),
                ("/tresorerie", "Trésorerie"),
                ("/admin/cartes", "Cartes"),
            ],
        )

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

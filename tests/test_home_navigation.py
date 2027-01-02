import os
import re
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")

from routers.pages import accueil, annonces_publiques
from routers.templates import templates
from starlette.requests import Request


class HomeNavigationTests(unittest.TestCase):
    def request(self, path="/"):
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        })

    @patch("routers.pages._charger_annonces_publiees", return_value=[])
    @patch("routers.pages.peut_gerer_affectations", return_value=True)
    @patch("routers.pages.peut_preparer_itineraires", return_value=True)
    def test_connected_courier_sees_its_full_menu_on_home(
        self,
        _peut_preparer,
        _peut_gerer,
        _charger_missions,
    ):
        utilisateur = SimpleNamespace(
            id=1,
            role="coursier",
            peut_acceder_commandes=True,
        )
        db = Mock()
        db.scalar.return_value = SimpleNamespace(
            image_url="https://example.test/ba.png",
            nom="Ba",
            clan="Humains",
        )
        db.execute.return_value.all.return_value = []
        db.scalars.return_value.all.return_value = []

        body = accueil(self.request(), utilisateur, db).body.decode()
        header = body.split("</header>", 1)[0]

        for path in (
            "/",
            "/coursier",
            "/affectations",
            "/clients",
            "/commandes",
            "/trajets",
        ):
            self.assertIn(f'href="{path}"', header)
        self.assertNotIn('href="/preparation-itineraires"', header)
        self.assertNotIn('href="/admin/annonces"', header)
        self.assertIn('action="/logout"', header)
        self.assertNotIn('href="/annonces"', header)
        self.assertIn("Médiéval Relais", header)
        self.assertIn("assets/images/k/logo-3q6qe5we7gh4rkm.png", header)
        self.assertNotIn("La faction marchande d’Angémoniaque", header)
        self.assertNotIn("Entrer dans la Guilde", body)
        discover_action = body.split(
            '<a class="scene-door-link scene-door-link--discover"', 1
        )[1].split("</a>", 1)[0]
        self.assertIn("/static/images/LogoMR04.png", discover_action)
        portraits = re.findall(
            r'<img class="character-profile-portrait".*?>',
            body,
            flags=re.DOTALL,
        )
        self.assertEqual(len(portraits), 1)
        self.assertTrue(
            all("https://example.test/ba.png" in image for image in portraits)
        )
        self.assertEqual(
            body.count(
                'href="https://www.angemoniaque.com/messagerie?destinataire=121"'
            ),
            1,
        )

    @patch("routers.pages._charger_annonces_publiees", return_value=[])
    def test_home_displays_completed_order_count_and_tracking_labels(
        self,
        _charger_missions,
    ):
        db = Mock()
        db.scalar.side_effect = [None, 42, None]
        db.execute.return_value.all.return_value = []
        db.scalars.return_value.all.return_value = []

        body = accueil(self.request(), None, db).body.decode()

        self.assertIn("Déjà 42 commandes clients honorées.", body)
        self.assertIn("Saisissez votre référence commande", body)
        self.assertIn("Suivre votre colis", body)
        self.assertNotIn("La faction veille sur les plis", body)
        self.assertNotIn("Suivez votre livraison", body)
        self.assertNotIn("Suivre la commande", body)
        self.assertIn("Dernières nouvelles", body)
        self.assertNotIn("Affichage de la guilde", body)
        self.assertIn('href="/annonces"', body)
        self.assertIn("Afficher le Tableau des annonces", body)
        self.assertIn("/static/images/LogoMR05.png", body)
        self.assertNotIn("Publiez votre annonce", body)
        self.assertNotIn('id="announcement-dialog"', body)

    @patch("routers.pages._charger_annonces_publiees", return_value=[])
    def test_missing_ba_uses_default_portrait_in_home_popup(
        self,
        _charger_missions,
    ):
        db = Mock()
        db.scalar.return_value = None
        db.execute.return_value.all.return_value = []
        db.scalars.return_value.all.return_value = []

        body = accueil(self.request(), None, db).body.decode()
        portraits = re.findall(
            r'<img class="character-profile-portrait".*?>',
            body,
            flags=re.DOTALL,
        )

        self.assertEqual(len(portraits), 1)
        self.assertTrue(
            all('/static/images/LogoMR03.png' in image for image in portraits)
        )

    @patch("routers.pages._charger_annonces_publiees", return_value=[])
    @patch("routers.pages.peut_gerer_affectations", return_value=True)
    @patch("routers.pages.peut_preparer_itineraires", return_value=True)
    def test_connected_courier_sees_its_menu_on_announcements(
        self,
        _peut_preparer,
        _peut_gerer,
        _charger_missions,
    ):
        utilisateur = SimpleNamespace(
            id=1,
            role="coursier",
            peut_acceder_commandes=True,
        )

        body = annonces_publiques(
            self.request("/annonces"),
            utilisateur,
            Mock(scalar=Mock(return_value=None)),
        ).body.decode()
        header = body.split("</header>", 1)[0]

        for path in (
            "/",
            "/coursier",
            "/affectations",
            "/clients",
            "/commandes",
            "/trajets",
        ):
            self.assertIn(f'href="{path}"', header)
        self.assertNotIn('href="/preparation-itineraires"', header)
        self.assertIn('action="/logout"', header)
        self.assertNotIn('href="/login"', header)

    @patch("routers.pages._charger_annonces_publiees", return_value=[])
    def test_disconnected_announcements_keeps_login_action(self, _charger_missions):
        db = Mock()
        db.scalar.return_value = None
        body = annonces_publiques(
            self.request("/annonces"),
            None,
            db,
        ).body.decode()
        header = body.split("</header>", 1)[0]

        self.assertIn('href="/login"', header)
        self.assertNotIn('id="primary-navigation"', header)
        self.assertIn('id="announcement-dialog"', body)
        self.assertIn('data-dialog-target="announcement-dialog"', body)
        self.assertIn("Publiez votre annonce", body)

    def test_disconnected_pages_have_only_right_aligned_login_action(self):
        pages = (
            ("login.html", {"erreur": None}),
            ("public_announcements.html", {"annonces": []}),
        )

        for template_name, context in pages:
            with self.subTest(page=template_name):
                body = templates.env.get_template(template_name).render(
                    utilisateur=None,
                    **context,
                )
                header = body.split("</header>", 1)[0]

                self.assertIn('href="/login"', header)
                self.assertNotIn('href="/annonces"', header)
                self.assertIn("Médiéval Relais", header)
                self.assertNotIn("MÉDIÉVAL RELAIS", header)


if __name__ == "__main__":
    unittest.main()

import os
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")

from fastapi.routing import APIRoute
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from database import annonce_config
from database.base import Base
from database.models import Annonce, Utilisateur
from dependencies.auth import exiger_admin
from routers.admin_annonces import (
    creer_annonce,
    liste_annonces,
    modifier_annonce,
    router,
)
from routers.pages import accueil, annonces_publiques
from routers.templates import templates


class AnnonceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.admin = Utilisateur(
            username="admin",
            email="admin@example.test",
            password_hash="unused",
            role="admin",
        )
        self.db.add(self.admin)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def request(path="/annonces"):
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        })

    def test_public_views_expose_only_annonces_publiees(self):
        self.db.add_all([
            Annonce(
                titre="Publiée visible",
                description="Texte public",
                date_publication=date(2026, 1, 5),
                illustration="Wanted Humain",
                statut="publiee",
            ),
            Annonce(
                titre="Brouillon privé",
                date_publication=date(2026, 1, 6),
                illustration="Wanted Ange",
                statut="brouillon",
            ),
            Annonce(
                titre="Archivée privée",
                date_publication=date(2026, 1, 7),
                illustration="Wanted Demon",
                statut="archivee",
            ),
        ])
        self.db.commit()

        pages = (
            annonces_publiques(self.request(), None, self.db),
            accueil(self.request("/"), None, self.db),
        )
        for response in pages:
            body = response.body.decode("utf-8")
            self.assertIn("Publiée visible", body)
            self.assertIn("/static/images/Wanted_Humain.png", body)
            self.assertIn("05/01/2026", body)
            self.assertNotIn("Brouillon privé", body)
            self.assertNotIn("Archivée privée", body)

    def test_manual_date_and_status_are_saved_without_auto_date(self):
        response = creer_annonce(
            request=self.request("/admin/annonces"),
            titre="Annonce de test",
            description="Texte",
            date_publication="2001-02-03",
            illustration="Wanted Ange",
            statut="brouillon",
            administrateur=self.admin,
            db=self.db,
        )
        annonce = self.db.scalar(
            select(Annonce).where(Annonce.titre == "Annonce de test")
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(annonce.date_publication, date(2001, 2, 3))
        self.assertEqual(annonce.statut, "brouillon")
        self.assertIsNone(annonce.template)

        response = modifier_annonce(
            request=self.request("/admin/annonces/1/modifier"),
            annonce_id=annonce.id,
            titre=annonce.titre,
            description="Texte publié",
            date_publication="2001-02-03",
            illustration="Wanted Ange",
            statut="publiee",
            administrateur=self.admin,
            db=self.db,
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(annonce.statut, "publiee")
        self.assertEqual(annonce.date_publication, date(2001, 2, 3))

    def test_admin_list_separates_published_drafts_and_archived(self):
        self.db.add_all([
            Annonce(
                titre="Liste publiée",
                date_publication=date(2026, 1, 1),
                illustration="Wanted Humain",
                statut="publiee",
            ),
            Annonce(
                titre="Liste brouillon",
                date_publication=date(2026, 1, 2),
                illustration="Wanted Ange",
                statut="brouillon",
            ),
            Annonce(
                titre="Liste archivée",
                date_publication=date(2026, 1, 3),
                illustration="Wanted Demon",
                statut="archivee",
            ),
        ])
        self.db.commit()

        body = liste_annonces(
            self.request("/admin/annonces"),
            self.admin,
            self.db,
        ).body.decode("utf-8")

        for title in ("Liste publiée", "Liste brouillon", "Liste archivée"):
            self.assertIn(title, body)
        self.assertIn("Annonces publiées", body)
        self.assertIn("Brouillons", body)
        self.assertIn("Annonces archivées", body)
        self.assertIn('href="/admin/annonces/nouvelle"', body)

    def test_missing_illustration_file_uses_existing_fallback(self):
        with patch.object(
            annonce_config,
            "_DOSSIER_IMAGES",
            Path(__file__).parent / "images_absentes",
        ):
            self.assertEqual(
                annonce_config.url_illustration_annonce("Wanted Humain"),
                "/static/images/LogoMR03.png",
            )

    def test_new_news_illustrations_resolve_to_existing_images(self):
        for valeur, fichier in (
            ("Wanted Humain", "Wanted_Humain.png"),
            ("Wanted Ange", "Wanted_Ange.png"),
            ("Wanted Demon", "Wanted_Demon.png"),
            ("News Enfer", "News_Enfer.png"),
            ("News Paradis", "News_Paradis.png"),
            ("News Terres Neutres", "News_Terres_Neutres.png"),
            ("News Advertisement", "News_Advertisement.png"),
        ):
            with self.subTest(illustration=valeur):
                self.assertEqual(
                    annonce_config.url_illustration_annonce(valeur),
                    f"/static/images/{fichier}",
                )

    def test_admin_routes_are_protected_and_form_hides_template(self):
        routes = [
            route for route in router.routes
            if isinstance(route, APIRoute)
        ]
        self.assertTrue(routes)
        self.assertTrue(all(
            any(
                dependency.call is exiger_admin
                for dependency in route.dependant.dependencies
            )
            for route in routes
        ))

        rendered = templates.env.get_template(
            "admin_annonce_form.html"
        ).render(
            utilisateur=SimpleNamespace(role="admin"),
            mode="creation",
            annonce_id=None,
            values={
                "titre": "",
                "description": "",
                "date_publication": "",
                "illustration": "Wanted Humain",
                "statut": "brouillon",
            },
            erreur=None,
            statuts_annonce={
                "brouillon": "Brouillon",
                "publiee": "Publiée",
                "archivee": "Archivée",
            },
            illustrations_annonce=annonce_config.ILLUSTRATIONS_ANNONCE,
            peut_preparer_itineraires=True,
            peut_gerer_clients=True,
        )
        self.assertIn('name="date_publication"', rendered)
        self.assertIn('name="illustration"', rendered)
        self.assertIn('name="statut"', rendered)
        self.assertIn("News Enfer", rendered)
        self.assertIn("News Paradis", rendered)
        self.assertIn("News Terres Neutres", rendered)
        self.assertIn("News Advertisement", rendered)
        self.assertNotIn('name="template"', rendered)


if __name__ == "__main__":
    unittest.main()

import os
import unittest
from datetime import date
from types import SimpleNamespace

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from database.base import Base
from database.models import Delit, Personnage, Utilisateur
from dependencies.auth import exiger_admin
from routers.admin import fiche_personnage
from routers.delits import (
    _charger_page,
    _valider_champs,
    creer_delit,
    detail_delit,
    liste_delits,
    modifier_delit,
    router,
)


class DelitTests(unittest.TestCase):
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
        self.personnage = Personnage(matricule="MR-1", nom="Personnage test")
        self.db.add_all([self.admin, self.personnage])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def request(path="/admin/delits"):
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

    def create_offense(self, title, status, start=None):
        delit = Delit(
            personnage_id=self.personnage.id,
            intitule=title,
            type="autre",
            statut=status,
            date_debut=start,
        )
        self.db.add(delit)
        return delit

    def test_one_character_can_have_multiple_offenses(self):
        first = self.create_offense("Premier", "actif")
        second = self.create_offense("Second", "brouillon")
        self.db.commit()

        self.assertNotEqual(first.id, second.id)
        self.assertEqual(len(self.personnage.delits), 2)

    def test_only_active_status_contributes_and_dates_do_not_change_it(self):
        for status in ("brouillon", "acquitte", "abandonne"):
            self.create_offense(status, status, date(2000, 1, 1))
        active = self.create_offense("Actif daté dans le passé", "actif", date(2000, 1, 1))
        second_active = self.create_offense("Deuxième actif", "actif")
        self.db.commit()

        actifs, total_actifs, _ = _charger_page(self.db, "actif", 1)
        autres, total_autres, _ = _charger_page(self.db, None, 1)
        rendered = fiche_personnage(
            self.request("/admin/personnages/1"),
            self.personnage.id,
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")

        self.assertEqual({delit.id for delit in actifs},
                         {active.id, second_active.id})
        self.assertEqual(total_actifs, 2)
        self.assertEqual(total_autres, 3)
        self.assertEqual({delit.statut for delit in autres},
                         {"brouillon", "acquitte", "abandonne"})
        self.assertEqual(active.statut, "actif")
        self.assertIn("Fiabilité : Personnage sur liste rouge", rendered)
        self.assertIn("character-reliability__title--red", rendered)
        self.assertIn("<th scope=\"col\">Intitulé</th>", rendered)
        self.assertIn("<th scope=\"col\">Dédommagement</th>", rendered)
        self.assertNotIn("<th scope=\"col\">Personnage</th>", rendered)

        active.statut = "acquitte"
        self.db.commit()
        toujours_sur_liste = fiche_personnage(
            self.request("/admin/personnages/1"),
            self.personnage.id,
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        self.assertIn("Fiabilité : Personnage sur liste rouge", toujours_sur_liste)

        second_active.statut = "abandonne"
        self.db.commit()
        rendu_fiable = fiche_personnage(
            self.request("/admin/personnages/1"),
            self.personnage.id,
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        self.assertIn("Fiabilité : Personnage fiable", rendu_fiable)
        self.assertIn("character-reliability__title--green", rendu_fiable)

    def test_validation_rejects_bad_references_types_dates_and_amount(self):
        base = (
            self.personnage.id, "Intitulé", "", "", "", "",
            "autre", "", "brouillon",
        )
        for changes, expected in (
            ((9999, *base[1:]), "personnage"),
            ((*base[:6], "categorie_inconnue", *base[7:]), "type"),
            ((*base[:8], "inconnu"), "statut"),
            ((base[0], base[1], "", "2025-03-01", "2025-02-01", "",
              "autre", "", "brouillon"), "date"),
            ((*base[:5], "-1", *base[6:]), "dédommagement"),
            ((*base[:5], "2147483648", *base[6:]), "maximal"),
        ):
            with self.subTest(expected=expected):
                valeurs, erreur = _valider_champs(self.db, *changes)
                self.assertIsNone(valeurs)
                self.assertIn(expected, erreur.lower())

    def test_creation_and_modification_use_manually_selected_status(self):
        response = creer_delit(
            request=self.request("/admin/delits"),
            personnage_id=self.personnage.id,
            intitule="Délit daté",
            motif="Motif",
            date_debut="2000-01-01",
            date_fin="2000-02-01",
            dedommagement_po="25",
            type_delit="mauvais_payeur",
            note_interne="Note privée",
            statut="brouillon",
            administrateur=self.admin,
            db=self.db,
        )
        delit = self.db.scalar(
            select(Delit).where(Delit.intitule == "Délit daté")
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], f"/admin/delits/{delit.id}")
        self.assertEqual(delit.statut, "brouillon")

        response = modifier_delit(
            request=self.request(f"/admin/delits/{delit.id}/modifier"),
            delit_id=delit.id,
            personnage_id=self.personnage.id,
            intitule="Délit daté modifié",
            motif="Motif modifié",
            date_debut="1999-01-01",
            date_fin="1999-02-01",
            dedommagement_po="0",
            type_delit="autre",
            note_interne="Note privée modifiée",
            statut="actif",
            administrateur=self.admin,
            db=self.db,
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(delit.statut, "actif")
        self.assertEqual(delit.date_debut, date(1999, 1, 1))
        self.assertEqual(delit.dedommagement_po, 0)
        detail = detail_delit(
            self.request(f"/admin/delits/{delit.id}"),
            delit.id,
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        self.assertIn("Note privée modifiée", detail)

    def test_lists_have_separate_pagination_and_status_groups(self):
        for index in range(21):
            self.create_offense(f"Actif {index}", "actif", date(2020, 1, 1))
            self.create_offense(f"Autre {index}", "brouillon", date(2020, 1, 1))
        self.db.commit()

        response = liste_delits(
            self.request(),
            page_actifs=2,
            page_autres=2,
            administrateur=self.admin,
            db=self.db,
        )
        rendered = response.body.decode("utf-8")

        self.assertIn("/admin/delits?page_actifs=1&amp;page_autres=2", rendered)
        self.assertIn("/admin/delits?page_actifs=2&amp;page_autres=1", rendered)
        actifs = rendered.split('id="delits-actifs-title"', 1)[1].split(
            'id="autres-delits-title"', 1
        )[0]
        autres = rendered.split('id="autres-delits-title"', 1)[1]
        self.assertIn("Actif 0", actifs)
        self.assertNotIn("Autre 0", actifs)
        self.assertIn("Autre 0", autres)
        self.assertNotIn("Actif 0", autres)

    def test_admin_only_dependency_protects_delit_routes(self):
        delit_routes = [
            route for route in router.routes
            if getattr(route, "path", "").startswith("/admin/delits")
        ]
        self.assertTrue(delit_routes)
        self.assertTrue(all(
            any(dependency.call is exiger_admin for dependency in route.dependant.dependencies)
            for route in delit_routes
        ))
        with self.assertRaises(HTTPException) as raised:
            exiger_admin(SimpleNamespace(role="coursier"))
        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()

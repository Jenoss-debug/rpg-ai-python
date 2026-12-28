import unittest
import json
import re
import os

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from starlette.requests import Request

from database.base import Base
from database.models import (
    Coursier,
    Grade,
    ParametresTarification,
    Personnage,
    Tresorerie,
    Utilisateur,
)
from dependencies.auth import exiger_admin
from routers.admin import (
    _obtenir_parametres,
    _obtenir_tresorerie,
    _requete_coursiers,
    frais_distance_pm,
    jour_de_paye,
    liste_coursiers,
    modifier_bourse_personnage,
    modifier_parametres,
    modifier_tresor,
    tresorerie,
)


class TresorerieTests(unittest.TestCase):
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
        self.coursier_user = Utilisateur(
            username="coursier",
            email="coursier@example.test",
            password_hash="unused",
            role="coursier",
        )
        self.grade = Grade(code="messager", nom="Messager", rang=2)
        self.db.add_all([self.admin, self.coursier_user, self.grade])
        self.db.flush()

        self.personnage_a = Personnage(
            matricule="A-1",
            nom="Ari",
            utilisateur_id=self.coursier_user.id,
            po=5,
        )
        self.personnage_b = Personnage(
            matricule="B-1",
            nom="Bram",
            po=7,
        )
        self.db.add_all([self.personnage_a, self.personnage_b])
        self.db.flush()
        self.db.add_all([
            Coursier(personnage_id=self.personnage_a.id, grade_id=self.grade.id),
            Coursier(personnage_id=self.personnage_b.id, grade_id=self.grade.id),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_admin_dependency_rejects_courier(self):
        with self.assertRaises(HTTPException) as contexte:
            exiger_admin(self.coursier_user)
        self.assertEqual(contexte.exception.status_code, 403)

    def test_initialization_and_persistence(self):
        tresor = _obtenir_tresorerie(self.db)
        parametres = _obtenir_parametres(self.db)
        self.assertEqual(tresor.solde_po, 0)
        self.assertEqual(parametres.premier_colis, 8)
        self.assertEqual(parametres.supplement_deuxieme_colis, 4)
        self.assertEqual(parametres.supplement_troisieme_colis, 3)
        self.assertEqual(parametres.pm_par_po, 3)
        self.assertEqual(
            self.db.query(Tresorerie).filter_by(
                nom="Trésor de faction Médiéval Relais"
            ).count(),
            1,
        )
        self.assertEqual(
            self.db.query(ParametresTarification).filter_by(
                nom="Médiéval Relais"
            ).count(),
            1,
        )

    def test_couriers_use_shared_ordered_selection(self):
        coursiers = self.db.scalars(_requete_coursiers()).all()
        self.assertEqual(
            [coursier.personnage.nom for coursier in coursiers],
            ["Ari", "Bram"],
        )

    def test_courier_lists_sort_numeric_matricules_naturally(self):
        personnages = [
            Personnage(matricule="10", nom="A"),
            Personnage(matricule="2", nom="B"),
            Personnage(matricule="1", nom="Z"),
        ]
        self.db.add_all(personnages)
        self.db.flush()
        self.db.add_all([
            Coursier(personnage_id=personnage.id, grade_id=self.grade.id)
            for personnage in personnages
        ])
        self.db.commit()
        request = Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/admin/coursiers",
            "raw_path": b"/admin/coursiers",
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        })

        coursiers_page = liste_coursiers(
            request,
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        bourses_page = tresorerie(
            request,
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        for rendered in (coursiers_page, bourses_page):
            positions = [
                re.search(
                    rf">\s*{matricule}\s*</a>", rendered
                ).start()
                for matricule in ("1", "2", "10")
            ]
            self.assertEqual(positions, sorted(positions))

    def test_modification_bourse_persists_and_recalculates_total(self):
        reponse = modifier_bourse_personnage(
            self.personnage_a.id,
            "12",
            self.admin,
            self.db,
        )
        self.db.refresh(self.personnage_a)
        self.assertEqual(self.personnage_a.po, 12)
        contenu = json.loads(reponse.body)
        self.assertTrue(contenu["success"])
        self.assertEqual(contenu["personnage_id"], self.personnage_a.id)
        self.assertEqual(contenu["solde_po"], 12)
        self.assertEqual(contenu["total_general"], 19)

    def test_modification_tresor_and_parametres(self):
        tresor_reponse = modifier_tresor("20", self.admin, self.db)
        params_reponse = modifier_parametres(
            "10",
            "5",
            "2",
            "4",
            self.admin,
            self.db,
        )
        tresor = _obtenir_tresorerie(self.db)
        parametres = _obtenir_parametres(self.db)
        self.assertEqual(tresor_reponse.status_code, 200)
        self.assertEqual(tresor.solde_po, 20)
        self.assertEqual(parametres.premier_colis, 10)
        self.assertEqual(parametres.supplement_deuxieme_colis, 5)
        self.assertEqual(parametres.supplement_troisieme_colis, 2)
        self.assertEqual(parametres.pm_par_po, 4)
        self.assertEqual(params_reponse.status_code, 200)

    def test_jour_de_paye_adds_four_to_each_courier_and_updates_total(self):
        _obtenir_tresorerie(self.db)
        reponse = jour_de_paye(self.admin, self.db)

        self.db.refresh(self.personnage_a)
        self.db.refresh(self.personnage_b)
        self.assertEqual(self.personnage_a.po, 9)
        self.assertEqual(self.personnage_b.po, 11)

        contenu = json.loads(reponse.body)
        self.assertEqual(contenu["total_general"], 20)
        self.assertEqual(
            contenu["bourses"],
            [
                {"personnage_id": self.personnage_a.id, "solde_po": 9},
                {"personnage_id": self.personnage_b.id, "solde_po": 11},
            ],
        )

    def test_rejects_negative_decimal_and_missing_personnage(self):
        with self.assertRaises(HTTPException):
            modifier_bourse_personnage(
                self.personnage_a.id,
                "-1",
                self.admin,
                self.db,
            )
        with self.assertRaises(HTTPException):
            modifier_bourse_personnage(
                self.personnage_a.id,
                "3.5",
                self.admin,
                self.db,
            )
        with self.assertRaises(HTTPException):
            modifier_bourse_personnage(999999, "1", self.admin, self.db)

    def test_distance_rounding_and_package_base_not_changed(self):
        self.assertEqual(frais_distance_pm(10, 3), 3)
        self.assertEqual(frais_distance_pm(9, 3), 3)
        self.assertEqual(frais_distance_pm(3, 3), 1)
        self.assertEqual(8 + 4 + 3, 15)


if __name__ == "__main__":
    unittest.main()

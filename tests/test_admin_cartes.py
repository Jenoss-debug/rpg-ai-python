import os
import unittest

os.environ.setdefault("DB_PASSWORD", "test")

from fastapi import Request
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from database.base import Base
from database.models import Carte, CaseCarte
from routers.admin import (
    CarteAvecCases,
    CasePeinte,
    _enregistrer_cases_carte,
)


class EnregistrementCarteTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_reponse_apres_enregistrement_respecte_le_modele_et_persiste(self):
        carte = Carte(
            code="terres_neutres",
            nom="Terres neutres",
            largeur=10,
            hauteur=10,
        )
        self.db.add(carte)
        self.db.commit()
        request = Request({
            "type": "http",
            "method": "PUT",
            "scheme": "http",
            "server": ("testserver", 80),
            "path": "/api/admin/cartes/terres_neutres",
            "headers": [(b"origin", b"http://testserver")],
        })

        response = _enregistrer_cases_carte(
            [CasePeinte(x=0, y=0, terrain_code="plain", variant=1)],
            request,
            self.db,
            carte,
        )

        self.assertEqual(response["id"], carte.id)
        self.assertEqual(CarteAvecCases(**response).id, carte.id)
        self.assertEqual(
            self.db.scalars(select(CaseCarte)).all()[0].terrain_code,
            "plain",
        )


if __name__ == "__main__":
    unittest.main()

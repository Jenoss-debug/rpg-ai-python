import os
import unittest
from unittest.mock import patch

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from starlette.requests import Request

from database.base import Base
from database.models import (
    Client,
    Commande,
    Coursier,
    Delit,
    Grade,
    ParametresTarification,
    Personnage,
)
from routers.pages import accueil


class PublicGuildPresentationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def request():
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        })

    @patch("routers.pages._charger_annonces_publiees", return_value=[])
    def test_public_register_uses_configured_data_and_hides_internal_notes(
        self,
        _charger_annonces,
    ):
        self.db.add(ParametresTarification(
            nom="Barème public",
            premier_colis=10,
            supplement_deuxieme_colis=6,
            supplement_troisieme_colis=2,
            pm_par_po=4,
        ))
        grade = Grade(code="maitre", nom="Maître courrier", rang=4)
        client = Client(personnage=Personnage(
            matricule="CLIENT-1",
            nom="Voyageur",
        ))
        coursier_a = Coursier(
            personnage=Personnage(
                matricule="COUR-1",
                nom="Aveline",
                image_url="/static/images/aveline.png",
            ),
            grade=grade,
        )
        coursier_b = Coursier(
            personnage=Personnage(matricule="COUR-2", nom="Bertrand"),
            grade=grade,
        )
        personnage_liste_rouge = Personnage(
            matricule="RED-1",
            nom="Personnage signalé",
        )
        personnage_regulier = Personnage(
            matricule="RED-2",
            nom="Personnage acquitté",
        )
        self.db.add_all([
            client,
            coursier_a,
            coursier_b,
            personnage_liste_rouge,
            personnage_regulier,
        ])
        self.db.flush()
        self.db.add_all([
            Delit(
                personnage=personnage_liste_rouge,
                intitule="Dossier actif",
                motif="Motif confidentiel",
                note_interne="Note interne à ne jamais publier",
                type="autre",
                statut="actif",
            ),
            Delit(
                personnage=personnage_liste_rouge,
                intitule="Second dossier actif",
                type="autre",
                statut="actif",
            ),
            Delit(
                personnage=personnage_regulier,
                intitule="Dossier clos",
                type="autre",
                statut="acquitte",
            ),
            Commande(
                numero_commande=1,
                intitule="Commande livrée 1",
                service="achat",
                statut="terminee",
                client=client,
                coursier=coursier_a,
            ),
            Commande(
                numero_commande=2,
                intitule="Commande livrée 2",
                service="achat",
                statut="terminee",
                client=client,
                coursier=coursier_a,
            ),
            Commande(
                numero_commande=3,
                intitule="Commande en cours",
                service="achat",
                statut="confiee",
                client=client,
                coursier=coursier_a,
            ),
            Commande(
                numero_commande=4,
                intitule="Commande d’un autre coursier",
                service="achat",
                statut="terminee",
                client=client,
                coursier=coursier_b,
            ),
        ])
        self.db.commit()

        body = accueil(self.request(), None, self.db).body.decode("utf-8")

        self.assertIn("10 PO 🪙", body)
        self.assertIn("6 PO 🪙", body)
        self.assertIn("2 PO 🪙", body)
        self.assertIn("Frais de base", body)
        self.assertIn("Un coursier peut transporter", body)
        self.assertIn("jusqu’à 3 colis", body)
        self.assertIn("d’une même famille", body)
        self.assertIn("pour 4 PM parcourus", body)
        self.assertIn("1 PO 🪙", body)
        self.assertIn("ajouté une seule fois aux", body)
        self.assertIn("frais de base, quel que soit le nombre de colis.", body)
        self.assertNotIn("ajouté aux frais du premier colis", body)
        self.assertIn("/static/images/TarifsFaction.png", body)
        self.assertIn(
            "Le client règle directement au coursier les frais de livraison",
            body,
        )
        self.assertLess(
            body.index("Frais de distance"),
            body.index("Règlement et remise"),
        )
        self.assertLess(
            body.index("Règlement et remise"),
            body.index("/static/images/TarifsFaction.png"),
        )
        self.assertIn("Ramasser un objet au sol ne coûte pas de Point d'Action", body)
        self.assertNotIn("Demander un transport", body)
        self.assertIn('id="faction"', body)
        self.assertIn('id="tarifs"', body)
        self.assertIn('id="bons-livraison"', body)
        self.assertIn('id="suivi-livraisons"', body)
        self.assertIn('id="coursiers"', body)
        self.assertIn('id="liste-rouge"', body)
        self.assertIn("/static/images/HistoireFaction.png", body)
        self.assertIn("/static/images/BonCommandeFaction.png", body)
        self.assertIn("/static/images/SuiviLivraisonFaction.png", body)
        self.assertIn("met à la disposition de ses clients", body)
        self.assertIn("anticiper la réception", body)
        self.assertNotIn("se clients", body)
        self.assertNotIn("accéssible", body)
        self.assertIn("Devis envoyé", body)
        self.assertIn("Devis signé", body)
        self.assertIn("Refusée ou perdue", body)
        self.assertIn("une carte interactive", body)
        self.assertIn("ne sont pas facturés au client", body)
        self.assertIn("/static/images/aveline.png", body)
        self.assertIn("Maître courrier", body)
        self.assertRegex(body, r">\s*2\s*commandes terminées")
        self.assertIn("Bertrand", body)
        self.assertRegex(body, r">\s*1\s*commande terminée")
        self.assertIn("Personnage signalé", body)
        self.assertEqual(body.count("Personnage signalé"), 1)
        self.assertNotIn("Personnage acquitté", body)
        self.assertNotIn("Motif confidentiel", body)
        self.assertNotIn("Note interne à ne jamais publier", body)
        self.assertNotIn("Commande livrée 1", body)


if __name__ == "__main__":
    unittest.main()

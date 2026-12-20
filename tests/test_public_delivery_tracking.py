import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("DB_PASSWORD", "test")

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from database.base import Base
from database.models import Carte, CaseCarte, Personnage
from routers.commandes import (
    _charger_donnees_suivi_livraison,
    obtenir_donnees_suivi_livraison,
)


class PublicDeliveryTrackingTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_api_uses_route_map_and_filters_public_data(self):
        route_map = Carte(
            code="route-map",
            nom="Route",
            largeur=5,
            hauteur=5,
        )
        mission_map = Carte(
            code="mission-map",
            nom="Mission",
            largeur=5,
            hauteur=5,
        )
        self.db.add_all([route_map, mission_map])
        self.db.flush()
        self.db.add(
            CaseCarte(
                carte_id=route_map.id,
                x=1,
                y=1,
                terrain_code="plain",
                variant=1,
            )
        )

        courier = Personnage(
            matricule="121",
            nom="Coursier public",
            carte_id=route_map.id,
            coord_x=2,
            coord_y=2,
            clan="Humains",
        )
        valid_portal = Personnage(
            matricule="PORTAL-1",
            nom="Portail public",
            carte_id=route_map.id,
            coord_x=0,
            coord_y=0,
            clan="Portail",
        )
        outside_portal = Personnage(
            matricule="PORTAL-2",
            nom="Portail hors carte",
            carte_id=route_map.id,
            coord_x=5,
            coord_y=4,
            clan="Portail",
        )
        other_map_portal = Personnage(
            matricule="PORTAL-3",
            nom="Portail autre carte",
            carte_id=mission_map.id,
            coord_x=1,
            coord_y=1,
            clan="Portail",
        )
        self.db.add_all([courier, valid_portal, outside_portal, other_map_portal])
        self.db.flush()

        requested_order = SimpleNamespace(id=10)
        other_order = SimpleNamespace(id=11)
        route_steps = [
            SimpleNamespace(
                id=20,
                position=0,
                x=0,
                y=0,
                carte_id=route_map.id,
                commentaire="Commentaire demandé",
                commandes=[requested_order],
            ),
            SimpleNamespace(
                id=21,
                position=1,
                x=1,
                y=1,
                carte_id=route_map.id,
                commentaire="Commentaire privé",
                commandes=[other_order],
            ),
        ]
        command = SimpleNamespace(
            id=requested_order.id,
            statut="confiee",
            coursier=SimpleNamespace(personnage=courier),
            mission=SimpleNamespace(
                carte=mission_map,
                trajet=SimpleNamespace(
                    carte_id=route_map.id,
                    etapes=route_steps,
                ),
            ),
        )

        with patch(
            "routers.commandes._charger_donnees_suivi_livraison",
            return_value=(command, None),
        ), patch(
            "routers.commandes.obtenir_utilisateur_connecte",
            return_value=None,
        ):
            result = obtenir_donnees_suivi_livraison(
                request=SimpleNamespace(session={}),
                ref="MR-ABC123XY",
                db=self.db,
            )

        self.assertEqual(result["carte"]["code"], "route-map")
        self.assertEqual(
            {personnage["nom"] for personnage in result["personnages"]},
            {"Coursier public", "Portail public"},
        )
        self.assertEqual(
            next(
                personnage["matricule"]
                for personnage in result["personnages"]
                if personnage["nom"] == "Coursier public"
            ),
            "121",
        )
        self.assertEqual(
            next(
                personnage["famille"]
                for personnage in result["personnages"]
                if personnage["nom"] == "Coursier public"
            ),
            "Soldats",
        )
        self.assertIsNone(valid_portal.utilisateur_id)
        self.assertEqual(len(result["etapes"]), 1)
        self.assertEqual(result["etapes"][0]["commentaire"], "Commentaire demandé")
        self.assertTrue(
            all("id" not in personnage for personnage in result["personnages"])
        )

        with patch(
            "routers.commandes._charger_donnees_suivi_livraison",
            return_value=(command, None),
        ), patch(
            "routers.commandes.obtenir_utilisateur_connecte",
            return_value=SimpleNamespace(role="admin"),
        ):
            admin_result = obtenir_donnees_suivi_livraison(
                request=SimpleNamespace(session={"user_id": 1}),
                ref="MR-ABC123XY",
                db=self.db,
            )

        self.assertEqual(
            {
                personnage["nom"]: personnage["id"]
                for personnage in admin_result["personnages"]
            },
            {
                "Coursier public": courier.id,
                "Portail public": valid_portal.id,
            },
        )

    def test_missing_route_map_returns_availability_message(self):
        command = SimpleNamespace(
            statut="confiee",
            mission=SimpleNamespace(
                trajet=SimpleNamespace(carte_id=999),
            ),
        )
        db = SimpleNamespace(get=lambda model, key: None)
        with patch(
            "routers.commandes._charger_commande_par_reference",
            return_value=command,
        ):
            loaded_command, message = _charger_donnees_suivi_livraison(
                db,
                "MR-ABC123XY",
            )

        self.assertIs(loaded_command, command)
        self.assertIn("carte associée à l’itinéraire", message)

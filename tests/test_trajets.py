import asyncio
import unittest
import os
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("DB_PASSWORD", "test")

from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from database.base import Base
from database.models import (
    Carte,
    Commande,
    EtapeTrajet,
    Mission,
    Trajet,
    etapes_trajets_commandes,
)
from routers.pages import preparation_itineraires
from routers.templates import templates
from routers.trajets import (
    _normaliser_commentaire_etape,
    _definir_commandes_etape,
    creer_trajet,
    detacher_trajet,
    modifier_trajet,
    modifier_associations_etape,
    obtenir_trajet,
    rattacher_trajet,
    statut_trajet,
    supprimer_trajet,
)


class JsonRequest:
    def __init__(self, payload):
        self.payload = payload

    async def json(self):
        return self.payload


class StatutTrajetTests(unittest.TestCase):
    def test_brouillon_sans_mission(self):
        assert statut_trajet(Trajet(mission=None)) == "brouillon"

    def test_actif_pour_mission_active(self):
        for code in ("brouillon", "ouverte", "en_cours"):
            assert statut_trajet(Trajet(mission=Mission(statut=code))) == "actif"

    def test_archive_pour_mission_terminee_ou_annulee(self):
        for code in ("terminee", "annulee"):
            assert statut_trajet(Trajet(mission=Mission(statut=code))) == "archive"


class TrajetDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_trajet_sans_mission_peut_etre_enregistre(self):
        carte = Carte(code="test", nom="Test", largeur=10, hauteur=10)
        trajet = Trajet(nom="Estimation", mission=None, carte=carte)
        self.db.add(trajet)
        self.db.commit()
        assert trajet.id is not None
        assert trajet.mission is None

    def test_suppression_brouillon_supprime_etapes_et_associations_sans_supprimer_commandes(self):
        carte = Carte(code="test", nom="Test", largeur=10, hauteur=10)
        trajet = Trajet(nom="À supprimer", mission=None, carte=carte)
        commande = Commande(
            reference_commande="TEST-00001",
            numero_commande=1,
            intitule="Commande conservée",
            service="achat",
            client_id=1,
        )
        etape = EtapeTrajet(
            trajet=trajet,
            carte=carte,
            position=0,
            x=1,
            y=1,
            commandes=[commande],
        )
        self.db.add_all([trajet, commande, etape])
        self.db.commit()
        trajet_id = trajet.id
        etape_id = etape.id
        commande_id = commande.id

        response = supprimer_trajet(
            trajet_id=trajet_id,
            utilisateur=None,
            db=self.db,
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/trajets")
        self.db.expire_all()
        self.assertIsNone(self.db.get(Trajet, trajet_id))
        self.assertIsNone(self.db.get(EtapeTrajet, etape_id))
        self.assertIsNotNone(self.db.get(Commande, commande_id))
        self.assertEqual(
            self.db.scalar(select(func.count()).select_from(etapes_trajets_commandes)),
            0,
        )

    def test_suppression_refuse_un_trajet_rattache_a_une_mission(self):
        trajet = SimpleNamespace(
            id=13,
            mission_id=7,
            mission=SimpleNamespace(statut="ouverte"),
        )
        db = Mock()
        with patch("routers.trajets._charger_trajet", return_value=trajet):
            with self.assertRaises(HTTPException) as raised:
                supprimer_trajet(
                    trajet_id=13,
                    utilisateur=None,
                    db=db,
                )

        self.assertEqual(raised.exception.status_code, 409)
        db.delete.assert_not_called()
        db.commit.assert_not_called()

    def test_commentaires_sont_persistes_et_suivent_les_etapes_modifiees(self):
        carte = Carte(code="commentaires", nom="Commentaires", largeur=10, hauteur=10)
        self.db.add(carte)
        self.db.commit()

        created = asyncio.run(
            creer_trajet(
                request=JsonRequest(
                    {
                        "nom": "Route commentée",
                        "mission_id": None,
                        "etapes": [
                            {"carte_id": carte.id, "x": 0, "y": 0, "commentaire": "Départ"},
                            {"carte_id": carte.id, "x": 2, "y": 2, "commentaire": "Ancien détour"},
                            {"carte_id": carte.id, "x": 8, "y": 8, "commentaire": "Arrivée"},
                        ],
                    }
                ),
                utilisateur=None,
                db=self.db,
            )
        )
        trajet_id = created["id"]
        start_id, removed_id, arrival_id = [
            step["id"] for step in created["etapes"]
        ]

        updated = asyncio.run(
            modifier_trajet(
                trajet_id=trajet_id,
                request=JsonRequest(
                    {
                        "etapes": [
                            {
                                "id": start_id,
                                "carte_id": carte.id,
                                "x": 0,
                                "y": 0,
                                "commentaire": "Départ",
                            },
                            {
                                "id": arrival_id,
                                "carte_id": carte.id,
                                "x": 7,
                                "y": 8,
                            },
                            {
                                "id": None,
                                "carte_id": carte.id,
                                "x": 4,
                                "y": 4,
                                "commentaire": "Nouveau détour",
                            },
                        ]
                    }
                ),
                utilisateur=None,
                db=self.db,
            )
        )
        loaded = obtenir_trajet(
            trajet_id=trajet_id,
            utilisateur=None,
            db=self.db,
        )

        self.assertEqual([step["position"] for step in updated["etapes"]], [0, 1, 2])
        self.assertEqual(
            [step["commentaire"] for step in loaded["etapes"]],
            ["Départ", "Arrivée", "Nouveau détour"],
        )
        self.assertNotIn(removed_id, [step["id"] for step in loaded["etapes"]])
        self.assertEqual(loaded["etapes"][1]["y"], 8)

    def test_commentaire_est_facultatif_et_limite_a_300_caracteres(self):
        self.assertIsNone(_normaliser_commentaire_etape(""))
        self.assertEqual(_normaliser_commentaire_etape("a" * 300), "a" * 300)
        with self.assertRaises(HTTPException) as raised:
            _normaliser_commentaire_etape("a" * 301)
        self.assertEqual(raised.exception.status_code, 422)

    def test_sauvegarde_des_associations_preserve_le_commentaire(self):
        commande = SimpleNamespace(id=21)
        etape = SimpleNamespace(id=33, commentaire="Détour nécessaire", commandes=[])
        trajet = SimpleNamespace(
            id=13,
            mission_id=7,
            mission=SimpleNamespace(),
            etapes=[etape],
            updated_at=None,
        )
        db = Mock()
        db.scalars.return_value.all.return_value = [commande]

        with patch("routers.trajets._charger_trajet", return_value=trajet):
            asyncio.run(
                modifier_associations_etape(
                    trajet_id=13,
                    etape_id=33,
                    request=JsonRequest({"commande_ids": [21]}),
                    utilisateur=None,
                    db=db,
                )
            )

        self.assertEqual(etape.commandes, [commande])
        self.assertEqual(etape.commentaire, "Détour nécessaire")
        db.commit.assert_called_once()


class AssociationTrajetMissionTests(unittest.TestCase):
    def test_definir_commandes_etape_ne_retient_que_les_commandes_de_la_mission(self):
        commande = SimpleNamespace(id=21)
        etape = SimpleNamespace(commandes=[])
        trajet = SimpleNamespace(mission_id=7)
        db = Mock()
        db.scalars.return_value.all.return_value = [commande]

        _definir_commandes_etape(db, trajet, etape, [21])

        self.assertEqual(etape.commandes, [commande])

    def test_definir_commandes_etape_refuse_une_commande_hors_mission(self):
        etape = SimpleNamespace(commandes=[])
        trajet = SimpleNamespace(mission_id=7)
        db = Mock()
        db.scalars.return_value.all.return_value = []

        with self.assertRaises(HTTPException) as raised:
            _definir_commandes_etape(db, trajet, etape, [99])

        self.assertEqual(raised.exception.status_code, 422)

    def test_rattachement_associe_toutes_les_etapes_aux_commandes(self):
        commandes = [SimpleNamespace(id=21), SimpleNamespace(id=22)]
        etapes = [
            SimpleNamespace(commandes=[]),
            SimpleNamespace(commandes=[]),
        ]
        trajet = SimpleNamespace(
            id=13,
            mission_id=None,
            mission=None,
            etapes=etapes,
            updated_at=None,
        )
        mission = SimpleNamespace(id=7, statut="ouverte", trajet=None)
        db = Mock()
        db.get.return_value = mission
        db.scalars.return_value.all.return_value = commandes

        with patch("routers.trajets._charger_trajet", return_value=trajet):
            response = rattacher_trajet(
                trajet_id=13,
                mission_id=7,
                retour_mission_id=7,
                utilisateur=None,
                db=db,
            )

        self.assertIs(trajet.mission, mission)
        self.assertEqual([etape.commandes for etape in etapes], [commandes, commandes])
        self.assertEqual(response.headers["location"], "/admin/missions/7")
        db.commit.assert_called_once()

    def test_detachement_conserve_les_etapes_et_efface_leurs_commandes(self):
        etapes = [
            SimpleNamespace(commandes=[SimpleNamespace(id=21)]),
            SimpleNamespace(commandes=[SimpleNamespace(id=22)]),
        ]
        mission = SimpleNamespace(id=7)
        trajet = SimpleNamespace(
            id=13,
            mission_id=7,
            mission=mission,
            etapes=etapes,
            updated_at=None,
        )
        db = Mock()

        with patch("routers.trajets._charger_trajet", return_value=trajet):
            response = detacher_trajet(
                trajet_id=13,
                retour_mission_id=7,
                utilisateur=None,
                db=db,
            )

        self.assertIsNone(trajet.mission)
        self.assertIs(trajet.etapes, etapes)
        self.assertEqual([etape.commandes for etape in etapes], [[], []])
        self.assertEqual(response.headers["location"], "/admin/missions/7")
        db.commit.assert_called_once()

    def test_rattachement_refuse_un_trajet_deja_associe(self):
        trajet = SimpleNamespace(
            id=13,
            mission_id=8,
            mission=SimpleNamespace(id=8),
            etapes=[],
        )
        db = Mock()
        with patch("routers.trajets._charger_trajet", return_value=trajet):
            with self.assertRaises(HTTPException) as raised:
                rattacher_trajet(
                    trajet_id=13,
                    mission_id=7,
                    utilisateur=None,
                    db=db,
                )

        self.assertEqual(raised.exception.status_code, 409)
        db.commit.assert_not_called()


class MissionRouteContextTests(unittest.TestCase):
    @patch("routers.pages.peut_gerer_affectations", return_value=False)
    @patch("routers.pages.peut_gerer_clients", return_value=False)
    @patch("routers.pages.templates.TemplateResponse")
    def test_editeur_transmet_le_contexte_de_mission_a_la_creation(
        self,
        template_response,
        _peut_gerer_clients,
        _peut_gerer_affectations,
    ):
        mission = SimpleNamespace(id=7, statut="ouverte", trajet=None)
        commande = SimpleNamespace(
            id=21,
            reference_commande="MR-21",
            intitule="Livraison pour Ba",
            carte_id=3,
            coord_x=26,
            coord_y=45,
        )
        db = Mock()
        db.get.return_value = mission
        db.scalars.return_value.all.return_value = [commande]

        preparation_itineraires(
            request=Mock(),
            utilisateur=SimpleNamespace(),
            db=db,
            mission_id=7,
        )

        context = template_response.call_args.kwargs["context"]
        self.assertEqual(context["mission_id"], 7)
        self.assertIsNone(context["trajet_id"])
        self.assertEqual(
            context["mission_commandes"],
            [{
                "id": 21,
                "reference": "MR-21",
                "intitule": "Livraison pour Ba",
                "carte_id": 3,
                "x": 26,
                "y": 45,
            }],
        )

    @patch("routers.pages.peut_gerer_affectations", return_value=False)
    @patch("routers.pages.peut_gerer_clients", return_value=False)
    @patch("routers.pages.templates.TemplateResponse")
    def test_editeur_independant_ne_charge_pas_les_commandes_de_mission(
        self,
        template_response,
        _peut_gerer_clients,
        _peut_gerer_affectations,
    ):
        db = Mock()
        db.scalars.return_value.all.return_value = []

        preparation_itineraires(
            request=Mock(),
            utilisateur=SimpleNamespace(),
            db=db,
        )

        context = template_response.call_args.kwargs["context"]
        self.assertEqual(context["mission_commandes"], [])
        self.assertEqual(db.scalars.call_count, 1)

    def test_editeur_refuse_un_contexte_de_mission_devenu_obsolete(self):
        mission = SimpleNamespace(
            statut="ouverte",
            trajet=SimpleNamespace(id=13),
        )
        db = Mock()
        db.get.return_value = mission
        db.scalars.return_value.all.return_value = []

        with self.assertRaises(HTTPException) as raised:
            preparation_itineraires(
                request=Mock(),
                utilisateur=SimpleNamespace(),
                db=db,
                mission_id=7,
            )

        self.assertEqual(raised.exception.status_code, 409)


class RoutePlannerMissionDataTemplateTests(unittest.TestCase):
    def test_mission_commands_are_serialized_for_the_editor_cache(self):
        page = templates.env.get_template("route_planner.html").render(
            utilisateur=None,
            cartes=[SimpleNamespace(code="terres_neutres", nom="Terres neutres")],
            carte_selectionnee="terres_neutres",
            trajet_id=None,
            mission_id=7,
            mission_commandes=[
                {
                    "id": 21,
                    "reference": "MR-21",
                    "intitule": "Livraison pour Ba",
                    "carte_id": 3,
                    "x": 26,
                    "y": 45,
                }
            ],
        )

        self.assertIn('data-mission-id="7"', page)
        self.assertIn(
            '<script id="route-mission-commandes" type="application/json">'
            '[{"carte_id": 3, "id": 21, "intitule": "Livraison pour Ba", '
            '"reference": "MR-21", "x": 26, "y": 45}]'
            "</script>",
            page,
        )


class TrajetListTemplateTests(unittest.TestCase):
    def test_mission_link_and_map_button_are_rendered_for_each_trajet(self):
        now = datetime.now(timezone.utc)
        associe = SimpleNamespace(
            id=13,
            nom="Route du Nord",
            mission=SimpleNamespace(id=7, titre="Mission des remparts", statut="ouverte"),
            etapes=[SimpleNamespace(), SimpleNamespace()],
            updated_at=now,
        )
        brouillon = SimpleNamespace(
            id=14,
            nom=None,
            mission=None,
            etapes=[SimpleNamespace(), SimpleNamespace()],
            updated_at=now,
        )
        archive = SimpleNamespace(
            id=15,
            nom="Trajet terminé",
            mission=SimpleNamespace(id=8, titre="Mission terminée", statut="terminee"),
            etapes=[SimpleNamespace()],
            updated_at=now,
        )
        page = templates.env.get_template("trajets.html").render(
            utilisateur=None,
            peut_preparer_itineraires=True,
            trajets_a_traiter=[associe, brouillon],
            trajets_archives=[archive],
            total_a_traiter=2,
            total_archives=0,
            nombre_pages_a_traiter=1,
            nombre_pages_archives=1,
            page_a_traiter=1,
            page_archives=1,
            statut_trajet=statut_trajet,
        )

        self.assertIn('href="/admin/missions/7">Mission des remparts</a>', page)
        self.assertIn('href="/preparation-itineraires?trajet_id=13"', page)
        self.assertIn('aria-label="Cartographier le trajet Route du Nord"', page)
        self.assertIn("<th>Cartographier</th>", page)
        self.assertIn("Préparer un nouvel itinéraire", page)
        self.assertEqual(page.count("data-delete-trajet"), 1)
        self.assertIn('data-action="/api/trajets/14/supprimer"', page)
        self.assertNotIn('data-action="/api/trajets/13/supprimer"', page)
        self.assertNotIn('data-action="/api/trajets/15/supprimer"', page)
        self.assertIn("suppression définitive", page)
        self.assertIn('<form method="dialog">', page)
        self.assertIn('<form id="delete-trajet-form" method="post">', page)
        self.assertNotIn(">Ouvrir</a>", page)


if __name__ == "__main__":
    unittest.main()

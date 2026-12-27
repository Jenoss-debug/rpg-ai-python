import os
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("DB_PASSWORD", "test")

from fastapi import HTTPException

from routers.admin_missions import terminer_mission
from routers.templates import templates


class MissionTerminationTests(unittest.TestCase):
    def test_terminer_mission_met_a_jour_mission_et_commandes_associees(self):
        mission = SimpleNamespace(
            id=7,
            statut="en_cours",
            estimation_gain=42,
            gains=10,
        )
        commandes = [
            SimpleNamespace(statut="confiee", date_cloture=None),
            SimpleNamespace(statut="devis_signe", date_cloture=None),
        ]
        db = Mock()
        db.scalars.return_value.all.return_value = commandes
        avant_appel = datetime.now(timezone.utc)

        with patch("routers.admin_missions._obtenir_mission", return_value=mission):
            response = terminer_mission(
                mission_id=7,
                administrateur=SimpleNamespace(),
                db=db,
            )

        apres_appel = datetime.now(timezone.utc)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/admin/missions/7")
        self.assertEqual(mission.statut, "terminee")
        self.assertEqual(mission.gains, 42)
        for commande in commandes:
            self.assertEqual(commande.statut, "terminee")
            self.assertGreaterEqual(commande.date_cloture, avant_appel)
            self.assertLessEqual(commande.date_cloture, apres_appel)
        self.assertEqual(commandes[0].date_cloture, commandes[1].date_cloture)
        db.commit.assert_called_once()

    def test_terminer_mission_refuse_une_mission_non_active(self):
        db = Mock()
        mission = SimpleNamespace(id=7, statut="terminee")

        with (
            patch("routers.admin_missions._obtenir_mission", return_value=mission),
            self.assertRaises(HTTPException) as raised,
        ):
            terminer_mission(
                mission_id=7,
                administrateur=SimpleNamespace(),
                db=db,
            )

        self.assertEqual(raised.exception.status_code, 409)
        db.scalars.assert_not_called()
        db.commit.assert_not_called()


class MissionDetailActionsTemplateTests(unittest.TestCase):
    def test_action_terminer_est_affichee_uniquement_pour_mission_active(self):
        for statut in ("ouverte", "en_cours", "terminee", "annulee", "brouillon"):
            mission = SimpleNamespace(
                id=7,
                titre="Mission test",
                statut=statut,
                type_mission=SimpleNamespace(code="autre", nom="Autre"),
                publique=False,
                description="Description",
                description_publique=None,
                secteur=None,
                carte=SimpleNamespace(nom="Carte test"),
                depart_x=None,
                depart_y=None,
                arrivee_x=None,
                arrivee_y=None,
                estimation_gain=None,
                gains=None,
                recompense_po=None,
                created_at=datetime.now(timezone.utc),
                createur=None,
                client=None,
                grades_autorises=[],
            )
            page = templates.env.get_template("admin_mission_detail.html").render(
                utilisateur=SimpleNamespace(role="admin"),
                mission=mission,
                sans_client_coordonnees=False,
                libelle_statut=statut,
                grades_autorises=[],
                trajet_associe=None,
                trajets_brouillons=[],
                peut_associer_trajet=True,
                statut_trajet=lambda _trajet: "brouillon",
                affectations=[],
                coursiers_disponibles=[],
                commandes=[],
                peut_gerer_affectations=True,
            )

            self.assertEqual(
                "Terminer la mission" in page,
                statut in {"ouverte", "en_cours"},
            )
            self.assertIn(
                f'href="/admin/missions/{mission.id}/modifier"',
                page,
            )


if __name__ == "__main__":
    unittest.main()

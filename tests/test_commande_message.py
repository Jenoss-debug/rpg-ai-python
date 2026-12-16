import os
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-session-secret")

from routers.commandes import (
    STATUTS_COMMANDE,
    _commande_peut_generer_message_client,
)
from routers.templates import templates


class CommandeMessageStatusTests(unittest.TestCase):
    def test_message_is_available_only_before_quote_signature(self):
        for statut in STATUTS_COMMANDE:
            with self.subTest(statut=statut):
                self.assertEqual(
                    _commande_peut_generer_message_client(statut),
                    statut in {"en_attente", "devis_envoye"},
                )

    def test_unknown_status_does_not_enable_message(self):
        self.assertFalse(_commande_peut_generer_message_client("statut_inconnu"))

    def test_detail_renders_button_and_dialog_at_status_boundary(self):
        personnage = SimpleNamespace(
            id=5,
            nom="Éléonore",
            matricule="COU-123",
        )
        commande = SimpleNamespace(
            id=3,
            intitule="Livraison",
            numero_commande=123,
            reference_commande="MR-ABC123XY",
            service="achat",
            statut="",
            client=SimpleNamespace(
                id=7,
                personnage=SimpleNamespace(nom="Client", matricule="CLI-123"),
            ),
            mission=None,
            coursier=SimpleNamespace(personnage=personnage),
            date_demande=datetime.now(timezone.utc),
            date_prise_en_charge=None,
            date_cloture=None,
            date_signature_devis=None,
            nom_article="Épée",
            montant_article=125,
            frais_course_base=5,
            frais_distance=12,
            frais_livraison=17,
            nombre_cases=3,
            pm_estimes=None,
            delai_estime="2 jours",
            carte=None,
            coord_x=None,
            coord_y=None,
            mot_client=None,
        )
        utilisateur = SimpleNamespace(
            role="coursier",
            peut_acceder_commandes=True,
        )
        template = templates.get_template("commande_detail.html")

        for statut in STATUTS_COMMANDE:
            with self.subTest(statut=statut):
                commande.statut = statut
                html = template.render(
                    utilisateur=utilisateur,
                    peut_preparer_itineraires=False,
                    peut_gerer_affectations=False,
                    peut_gerer_clients=False,
                    peut_gerer_commandes=False,
                    peut_generer_message_client=(
                        _commande_peut_generer_message_client(statut)
                    ),
                    commande=commande,
                    services_commande={"achat": "Achat"},
                    statuts_commande=STATUTS_COMMANDE,
                )
                attendu = statut in {"en_attente", "devis_envoye"}
                self.assertEqual("data-client-message-open" in html, attendu)
                self.assertEqual('id="client-message-dialog"' in html, attendu)
                self.assertIn("Voir le suivi client", html)
                if attendu:
                    self.assertIn('data-item="Épée"', html)
                    self.assertIn('data-delivery-delay="2 jours"', html)


if __name__ == "__main__":
    unittest.main()

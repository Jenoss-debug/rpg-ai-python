import os
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-session-secret")

import routers.commandes as commandes_router
from routers.commandes import STATUTS_COMMANDE
from routers.templates import templates


class CommandeTrackingNavigationTests(unittest.TestCase):
    def setUp(self):
        self.commande = SimpleNamespace(
            id=42,
            intitule="Commande test",
            statut="en_attente",
            reference_commande="MR-ABC123XY",
            client=SimpleNamespace(
                personnage=SimpleNamespace(nom="Client test")
            ),
            date_demande=datetime.now(timezone.utc),
            date_signature_devis=None,
            date_prise_en_charge=None,
            date_cloture=None,
            nom_article="Article",
            montant_article=None,
            frais_course_base=None,
            frais_distance=None,
            frais_livraison=None,
            carte=None,
            coord_x=None,
            coord_y=None,
            mot_client=None,
            coursier=None,
            nombre_cases=None,
            pm_estimes=None,
        )

    def _render_tracking_page(self, utilisateur):
        request = SimpleNamespace(session={})
        navigation = {
            "peut_preparer_itineraires": False,
            "peut_gerer_affectations": False,
            "peut_gerer_clients": False,
        }
        with (
            patch.object(
                commandes_router,
                "obtenir_utilisateur_connecte",
                return_value=utilisateur,
            ),
            patch.object(
                commandes_router,
                "_charger_commande_par_reference",
                return_value=self.commande,
            ),
            patch.object(
                commandes_router,
                "_contexte_navigation",
                return_value=navigation,
            ),
            patch.object(
                commandes_router.templates,
                "TemplateResponse",
                side_effect=lambda **kwargs: kwargs["context"],
            ),
        ):
            context = commandes_router._rendre_page_suivi(
                request,
                db=None,
                reference=self.commande.reference_commande,
            )

        return templates.get_template("commande_suivi.html").render(**context)

    def _render_delivery_page(self, utilisateur):
        request = SimpleNamespace(session={})
        navigation = {
            "peut_preparer_itineraires": utilisateur is not None,
            "peut_gerer_affectations": False,
            "peut_gerer_clients": False,
        }
        with (
            patch.object(
                commandes_router,
                "obtenir_utilisateur_connecte",
                return_value=utilisateur,
            ),
            patch.object(
                commandes_router,
                "_charger_donnees_suivi_livraison",
                return_value=(None, "Commande introuvable."),
            ),
            patch.object(
                commandes_router,
                "_contexte_navigation",
                return_value=navigation,
            ),
            patch.object(
                commandes_router.templates,
                "TemplateResponse",
                side_effect=lambda **kwargs: kwargs["context"],
            ),
        ):
            context = commandes_router.suivre_livraison(
                request=request,
                ref=self.commande.reference_commande,
                db=None,
            )

        return templates.get_template("suivi_livraison.html").render(**context)

    def test_guest_sees_public_header_and_guild_return(self):
        html = self._render_tracking_page(None)

        self.assertIn('href="/login"', html)
        self.assertIn("Retour devant la guilde Médiéval Relais", html)
        self.assertNotIn("Retour sur la fiche commande", html)

    def test_authorized_courier_sees_app_header_and_order_return(self):
        utilisateur = SimpleNamespace(
            role="coursier",
            peut_acceder_commandes=True,
        )
        html = self._render_tracking_page(utilisateur)

        self.assertIn("Se déconnecter", html)
        self.assertIn('href="/commandes"', html)
        self.assertIn('href="/commandes/42"', html)
        self.assertIn("Retour sur la fiche commande", html)
        self.assertNotIn('href="/login"', html)

    def test_logged_in_user_without_order_access_keeps_guild_return(self):
        utilisateur = SimpleNamespace(
            role="coursier",
            peut_acceder_commandes=False,
        )
        html = self._render_tracking_page(utilisateur)

        self.assertIn("Se déconnecter", html)
        self.assertIn("Retour devant la guilde Médiéval Relais", html)
        self.assertNotIn('href="/commandes/42"', html)

    def test_guest_sees_public_header_on_delivery_tracking(self):
        html = self._render_delivery_page(None)

        self.assertIn('href="/login"', html)
        self.assertNotIn('id="primary-navigation"', html)

    def test_logged_in_user_sees_authenticated_navigation_on_delivery_tracking(self):
        utilisateur = SimpleNamespace(
            role="admin",
            peut_acceder_commandes=True,
        )
        html = self._render_delivery_page(utilisateur)

        self.assertIn('id="primary-navigation"', html)
        self.assertIn("Administration", html)
        self.assertIn("Se déconnecter", html)
        self.assertNotIn('href="/login"', html)


if __name__ == "__main__":
    unittest.main()

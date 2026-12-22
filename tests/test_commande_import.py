import os
import unittest

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")
os.environ.setdefault("SESSION_SECRET", "test-session-secret")

from routers.commandes import analyser_texte_commande_agemonaque


class CommandeImportParserTests(unittest.TestCase):
    def test_analyse_commande_complete(self):
        texte = (
            "Nº 60 — Achat — Sifflet (3 PO) pour Jenoss : En attente.\n"
            "Mot du client : Ceci est un test. Merci de ne pas tenir compte.\n"
            "Point de rendez-vous : (26, 45) sur Terres Neutres."
        )

        donnees = analyser_texte_commande_agemonaque(texte)

        self.assertEqual(donnees["erreurs"], [])
        self.assertEqual(donnees["numero"], "60")
        self.assertEqual(donnees["intitule"], "Achat — Sifflet")
        self.assertEqual(donnees["service"], "achat")
        self.assertEqual(donnees["nom_article"], "Sifflet")
        self.assertEqual(donnees["montant"], "3")
        self.assertEqual(donnees["client_nom"], "Jenoss")
        self.assertEqual(donnees["coord_x"], "26")
        self.assertEqual(donnees["coord_y"], "45")
        self.assertEqual(donnees["carte_nom"], "Terres Neutres")
        self.assertIn("Ceci est un test", donnees["mot_client"])

    def test_mot_client_absent_utilise_la_valeur_par_defaut(self):
        texte = (
            "Nº 61 — Achat — Pain (2 PO) pour Alice : En attente.\n"
            "Point de rendez-vous : (10, 11) sur Carte Temporaire."
        )

        donnees = analyser_texte_commande_agemonaque(texte)

        self.assertEqual(donnees["mot_client"], "Pas de consigne client")
        self.assertEqual(donnees["erreurs"], [])

    def test_analyse_entete_formatee_avec_retours_ligne_et_gras(self):
        texte = (
            "**Nº 60 — Achat — Sifflet**\n"
            "                                    (3 PO) pour Jenoss :\n"
            "                                    En attente.\n"
            "\n"
            "Mot du client : Ceci est un test. Merci de ne pas tenir compte "
            "de cette commande et de l'annuler à la fin du test.\n"
            "Point de rendez-vous : (26, 45) sur Terres Neutres."
        )

        donnees = analyser_texte_commande_agemonaque(texte)

        self.assertEqual(donnees["erreurs"], [])
        self.assertEqual(donnees["numero"], "60")
        self.assertEqual(donnees["intitule"], "Achat — Sifflet")
        self.assertEqual(donnees["montant"], "3")
        self.assertEqual(donnees["client_nom"], "Jenoss")
        self.assertEqual(donnees["statut_extrait"], "En attente")
        self.assertIn("Ceci est un test", donnees["mot_client"])
        self.assertEqual(donnees["carte_nom"], "Terres Neutres")

    def test_donnees_indispensables_manquantes_sont_signalees(self):
        donnees = analyser_texte_commande_agemonaque(
            "Nº 62 — Achat — Sifflet pour personne"
        )

        messages = " ".join(donnees["erreurs"])
        self.assertIn("montant", messages)
        self.assertIn("coordonnées", messages)


if __name__ == "__main__":
    unittest.main()

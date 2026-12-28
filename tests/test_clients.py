import unittest
import os

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault("DB_PASSWORD", "test-password")

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from starlette.requests import Request

from database.base import Base
from database.models import (
    Carte,
    Client,
    Commande,
    Delit,
    Mission,
    Personnage,
    TypeMission,
    Utilisateur,
)
from routers.clients import fiche_client, liste_clients, supprimer_client


class ClientsListTests(unittest.TestCase):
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
        self.db.add(self.admin)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def request(self):
        return Request({
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/clients",
            "raw_path": b"/clients",
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        })

    def ajouter_client(
        self, matricule, nom, commandes=0, statut="devis_signe"
    ):
        client = Client(
            personnage=Personnage(matricule=matricule, nom=nom)
        )
        self.db.add(client)
        self.db.flush()
        for index in range(commandes):
            self.db.add(Commande(
                numero_commande=int(matricule) * 10 + index,
                reference_commande=f"TEST-{int(matricule) * 10 + index:05}",
                intitule=f"Commande {index}",
                service="achat",
                statut=statut,
                client_id=client.id,
            ))
        return client

    def test_lists_separate_clients_from_prospects_and_sort_numerically(self):
        for matricule, statut, nombre in (
            ("10", "devis_signe", 2),
            ("2", "confiee", 1),
            ("1", "terminee", 1),
            ("4", "perdue", 1),
        ):
            self.ajouter_client(
                matricule,
                f"Personnage {matricule}",
                commandes=nombre,
                statut=statut,
            )
        for matricule in ("3", "11"):
            self.ajouter_client(matricule, f"Personnage {matricule}")
        self.ajouter_client(
            "12",
            "Prospect avec devis",
            commandes=1,
            statut="devis_envoye",
        )
        self.ajouter_client(
            "13",
            "Prospect avec commande refusée",
            commandes=1,
            statut="refusee",
        )
        self.ajouter_client(
            "14",
            "Prospect avec commande en attente",
            commandes=1,
            statut="en_attente",
        )
        self.db.commit()

        client_10 = (
            self.db.query(Client)
            .join(Personnage)
            .filter(Personnage.matricule == "10")
            .one()
        )
        client_10.personnage.image_url = "/static/images/avatar-10.png"
        rendered = liste_clients(
            self.request(),
            utilisateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        clients_html = rendered.split(
            'aria-labelledby="titre-clients">', 1
        )[1].split("</section>", 1)[0]
        prospects_html = rendered.split(
            'aria-labelledby="titre-prospects">', 1
        )[1].split("</section>", 1)[0]

        self.assertLess(clients_html.index(">1</a>"), clients_html.index(">2</a>"))
        self.assertLess(clients_html.index(">2</a>"), clients_html.index(">10</a>"))
        self.assertIn(f'href="/clients/{client_10.id}"', clients_html)
        self.assertIn(
            f'href="/admin/personnages/{client_10.personnage.id}"',
            clients_html,
        )
        self.assertIn('src="/static/images/avatar-10.png"', clients_html)
        self.assertIn('src="/static/images/LogoMR03.png"', clients_html)
        self.assertIn('<strong>2</strong>', clients_html)
        self.assertIn(">4</a>", clients_html)
        self.assertNotIn(">3</a>", clients_html)
        self.assertIn(">3</a>", prospects_html)
        self.assertIn(">11</a>", prospects_html)
        self.assertIn(">12</a>", prospects_html)
        self.assertIn(">13</a>", prospects_html)
        self.assertIn(">14</a>", prospects_html)
        self.assertIn("Devis associés", prospects_html)
        self.assertIn("<strong>1</strong>", prospects_html)
        self.assertNotIn("Profil métier", rendered)
        self.assertNotIn("Compte MR", rendered)
        self.assertIn("Commandes associées", rendered)

    def test_prospects_have_an_independent_pagination(self):
        for matricule in range(1, 22):
            self.ajouter_client(str(matricule), f"Prospect {matricule}")
        ordered_client = self.ajouter_client("50", "Client commanditaire", 1)
        self.db.commit()

        rendered = liste_clients(
            self.request(),
            page_prospects=2,
            utilisateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        prospects_html = rendered.split(
            'aria-labelledby="titre-prospects">', 1
        )[1].split("</section>", 1)[0]
        clients_html = rendered.split(
            'aria-labelledby="titre-clients">', 1
        )[1].split("</section>", 1)[0]

        self.assertIn(">21</a>", prospects_html)
        self.assertNotIn(">1</a>", prospects_html)
        self.assertIn("Page 2 sur 2", prospects_html)
        self.assertIn(">50</a>", clients_html)
        self.assertIn("1 résultat", clients_html)
        self.assertIn(f"/clients/{ordered_client.id}", clients_html)

    def test_reliability_column_uses_active_offenses_for_clients_and_prospects(self):
        red_client = self.ajouter_client("60", "Client rouge", commandes=1)
        red_prospect = self.ajouter_client("61", "Prospect rouge")
        self.ajouter_client("62", "Client fiable", commandes=1)
        self.ajouter_client("63", "Prospect fiable")
        self.db.add_all([
            Delit(
                personnage_id=red_client.personnage_id,
                intitule="Délit client",
                type="autre",
                statut="actif",
            ),
            Delit(
                personnage_id=red_prospect.personnage_id,
                intitule="Délit prospect",
                type="autre",
                statut="actif",
            ),
        ])
        self.db.commit()

        rendered = liste_clients(
            self.request(),
            utilisateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        clients_html = rendered.split(
            'aria-labelledby="titre-clients">', 1
        )[1].split("</section>", 1)[0]
        prospects_html = rendered.split(
            'aria-labelledby="titre-prospects">', 1
        )[1].split("</section>", 1)[0]

        self.assertIn(
            '<th class="client-reliability" scope="col">Fiabilité</th>',
            rendered,
        )
        for section_html, header in (
            (clients_html, "Commandes associées"),
            (prospects_html, "Devis associés"),
        ):
            self.assertGreater(
                section_html.index(
                    '<th class="client-reliability" scope="col">Fiabilité</th>'
                ),
                section_html.index(header),
            )
        self.assertIn('<td class="client-reliability">', rendered)
        self.assertIn("aria-label=\"Personnage sur liste rouge\"", clients_html)
        self.assertIn("aria-label=\"Personnage sur liste rouge\"", prospects_html)
        self.assertIn("aria-label=\"Personnage fiable\"", clients_html)
        self.assertIn("aria-label=\"Personnage fiable\"", prospects_html)
        self.assertNotIn("Note interne", rendered)

    def test_client_detail_shows_character_identity_and_delete_confirmation(self):
        client = self.ajouter_client("40", "Personnage lié")
        self.db.commit()

        rendered = fiche_client(
            self.request(),
            client.id,
            utilisateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")

        self.assertIn("<dt>Client</dt>", rendered)
        self.assertIn("<dd>Personnage lié</dd>", rendered)
        self.assertIn(
            f'href="/admin/personnages/{client.personnage_id}"',
            rendered,
        )
        self.assertNotIn("Compte MR", rendered)
        self.assertNotIn("Profil Coursier", rendered)
        self.assertIn('id="open-delete-client-dialog"', rendered)
        self.assertIn("<dt>Type</dt>", rendered)
        self.assertIn("<dd>Prospect</dd>", rendered)
        self.assertIn(
            f'action="/clients/{client.id}/supprimer"',
            rendered,
        )

    def test_client_type_uses_qualifying_order_statuses(self):
        client = self.ajouter_client(
            "43",
            "Client avec commande perdue",
            commandes=1,
            statut="perdue",
        )
        self.db.commit()

        rendered = fiche_client(
            self.request(),
            client.id,
            utilisateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")

        self.assertIn("<dt>Type</dt>", rendered)
        self.assertIn("<dd>Client</dd>", rendered)

    def test_client_with_commands_cannot_be_deleted_by_direct_post(self):
        client = self.ajouter_client("41", "Client commanditaire", commandes=1)
        self.db.commit()

        response = supprimer_client(client.id, self.admin, self.db)

        self.assertEqual(response.status_code, 303)
        self.assertEqual(
            response.headers["location"],
            f"/clients/{client.id}?suppression_bloquee=1",
        )
        self.assertIsNotNone(self.db.get(Client, client.id))
        page = fiche_client(
            self.request(),
            client.id,
            suppression_bloquee=True,
            utilisateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        self.assertIn(
            "Ce client ne peut pas être supprimé car il possède des commandes enregistrées.",
            page,
        )
        self.assertNotIn(
            f'action="/clients/{client.id}/supprimer"',
            page,
        )

    def test_deleting_client_unlinks_missions_but_keeps_personnage(self):
        client = self.ajouter_client("42", "Client avec mission")
        carte = Carte(code="suppression", nom="Suppression", largeur=1, hauteur=1)
        type_mission = TypeMission(code="suppression", nom="Suppression")
        self.db.add_all([carte, type_mission])
        self.db.flush()
        mission = Mission(
            titre="Mission liée",
            description="Mission sans commande",
            type_mission_id=type_mission.id,
            carte_id=carte.id,
            client_id=client.id,
        )
        self.db.add(mission)
        self.db.commit()
        client_id = client.id
        personnage_id = client.personnage_id
        mission_id = mission.id

        response = supprimer_client(client_id, self.admin, self.db)
        self.db.expire_all()

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/clients")
        self.assertIsNone(self.db.get(Client, client_id))
        self.assertIsNotNone(self.db.get(Personnage, personnage_id))
        self.assertIsNone(self.db.get(Mission, mission_id).client_id)


if __name__ == "__main__":
    unittest.main()

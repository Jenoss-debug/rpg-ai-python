import unittest
from types import SimpleNamespace

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from database.base import Base
from database.models import Carte, Personnage, Utilisateur
from dependencies.auth import exiger_admin
from routers.admin import (
    PositionPersonnage,
    deplacer_personnage,
    lire_personnages_carte,
    liste_personnages,
    router,
)
from routers.templates import templates
from starlette.requests import Request


class CharacterMovementTests(unittest.TestCase):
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
        self.player = Utilisateur(
            username="player",
            email="player@example.test",
            password_hash="unused",
            role="coursier",
        )
        self.other_player = Utilisateur(
            username="other",
            email="other@example.test",
            password_hash="unused",
            role="coursier",
        )
        self.terre_neutre = Carte(
            code="terres_neutres",
            nom="Terres Neutres",
            largeur=4,
            hauteur=3,
        )
        self.paradis = Carte(
            code="paradis",
            nom="Paradis",
            largeur=6,
            hauteur=5,
        )
        self.db.add_all([
            self.admin,
            self.player,
            self.other_player,
            self.terre_neutre,
            self.paradis,
        ])
        self.db.flush()
        self.character = Personnage(
            matricule="121",
            nom="Ba",
            utilisateur_id=self.player.id,
            coord_x=1,
            coord_y=1,
            carte_id=self.terre_neutre.id,
        )
        self.occupant = Personnage(
            matricule="122",
            nom="Be",
            utilisateur_id=self.other_player.id,
            coord_x=2,
            coord_y=2,
            carte_id=self.terre_neutre.id,
        )
        self.db.add_all([self.character, self.occupant])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def request(self):
        return Request({
            "type": "http",
            "method": "PATCH",
            "scheme": "http",
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
            "path": f"/api/personnages/{self.character.id}/position",
            "raw_path": (
                f"/api/personnages/{self.character.id}/position".encode()
            ),
            "query_string": b"",
            "headers": [
                (b"host", b"testserver"),
                (b"origin", b"http://testserver"),
            ],
            "http_version": "1.1",
            "asgi": {"version": "3.0"},
        })

    def move(self, x, y, plan="terres_neutres"):
        return deplacer_personnage(
            self.character.id,
            PositionPersonnage(x=x, y=y, plan=plan),
            self.request(),
            self.db,
        )

    def test_move_updates_existing_character_coordinates_and_plan(self):
        result = self.move(4, 3, "paradis")

        self.db.refresh(self.character)
        self.assertEqual(result["id"], self.character.id)
        self.assertEqual(
            (self.character.coord_x, self.character.coord_y),
            (4, 3),
        )
        self.assertEqual(self.character.carte_id, self.paradis.id)
        self.assertEqual(self.db.query(Personnage).count(), 2)

    def test_move_rejects_an_occupied_cell_without_changing_position(self):
        with self.assertRaises(HTTPException) as raised:
            self.move(2, 2)

        self.assertEqual(raised.exception.status_code, 409)
        self.db.refresh(self.character)
        self.assertEqual(
            (self.character.coord_x, self.character.coord_y),
            (1, 1),
        )
        self.assertEqual(self.character.carte_id, self.terre_neutre.id)

    def test_move_rejects_coordinates_outside_the_selected_map(self):
        with self.assertRaises(HTTPException) as raised:
            self.move(4, 1)

        self.assertEqual(raised.exception.status_code, 400)
        self.db.refresh(self.character)
        self.assertEqual(self.character.coord_x, 1)

    def test_negative_coordinates_are_rejected_by_the_request_model(self):
        with self.assertRaises(ValidationError):
            PositionPersonnage(x=-1, y=0, plan="terres_neutres")

    def test_portal_without_user_can_be_moved_and_keeps_full_position(self):
        portal = Personnage(
            matricule="PORTAIL-1",
            nom="Portail 1",
            utilisateur_id=None,
            clan="Portail",
            coord_x=0,
            coord_y=0,
            carte_id=self.terre_neutre.id,
        )
        self.db.add(portal)
        self.db.commit()

        result = deplacer_personnage(
            portal.id,
            PositionPersonnage(x=3, y=2, plan="terres_neutres"),
            self.request(),
            self.db,
        )

        self.db.refresh(portal)
        self.assertEqual(result["id"], portal.id)
        self.assertEqual((portal.coord_x, portal.coord_y), (3, 2))
        self.assertEqual(portal.carte_id, self.terre_neutre.id)
        self.assertIsNone(portal.utilisateur_id)

    def test_portal_collision_is_enforced_without_a_user_account(self):
        portal = Personnage(
            matricule="PORTAIL-2",
            nom="Portail 2",
            utilisateur_id=None,
            clan="Portail",
            coord_x=2,
            coord_y=2,
            carte_id=self.terre_neutre.id,
        )
        self.db.add(portal)
        self.db.commit()

        with self.assertRaises(HTTPException) as raised:
            deplacer_personnage(
                self.character.id,
                PositionPersonnage(x=2, y=2, plan="terres_neutres"),
                self.request(),
                self.db,
            )
        self.assertEqual(raised.exception.status_code, 409)

    def test_map_route_includes_portals_but_not_unlinked_classic_characters(self):
        portal = Personnage(
            matricule="PORTAIL-3",
            nom="Portail 3",
            utilisateur_id=None,
            clan="Portail",
            coord_x=0,
            coord_y=0,
            carte_id=self.terre_neutre.id,
            image_url=(
                "https://www.angemoniaque.com/files/contenu/camp/"
                "entite/portail/1.png"
            ),
        )
        unlinked = Personnage(
            matricule="121-UNLINKED",
            nom="Sans compte",
            utilisateur_id=None,
            clan="Humains",
            coord_x=3,
            coord_y=2,
            carte_id=self.terre_neutre.id,
        )
        self.db.add_all([portal, unlinked])
        self.db.commit()

        result = lire_personnages_carte(
            "terres_neutres",
            self.db,
        )
        matricules = {item["matricule"] for item in result["personnages"]}
        self.assertIn("PORTAIL-3", matricules)
        self.assertNotIn("121-UNLINKED", matricules)

    def test_character_list_filters_by_clan_and_name(self):
        matching = Personnage(
            matricule="PORTAIL-10",
            nom="Signal du Nord",
            utilisateur_id=None,
            clan="Portail",
        )
        other = Personnage(
            matricule="PORTAIL-11",
            nom="Signal du Sud",
            utilisateur_id=None,
            clan="Portail",
        )
        classic = Personnage(
            matricule="HUMAIN-10",
            nom="Signal du Nord",
            utilisateur_id=None,
            clan="Humains",
        )
        self.db.add_all([matching, other, classic])
        self.db.commit()

        response = liste_personnages(
            self.request(),
            clan="Portail",
            nom="nOrD",
            administrateur=self.admin,
            db=self.db,
        )
        rendered = response.body.decode("utf-8")
        self.assertIn("PORTAIL-10", rendered)
        self.assertNotIn("PORTAIL-11", rendered)
        self.assertNotIn("HUMAIN-10", rendered)
        self.assertIn("<th scope=\"col\">Clan</th>", rendered)

    def test_character_list_is_sorted_and_limited_to_twenty_per_page(self):
        self.db.add_all([
            Personnage(
                matricule=f"HUM-{index:02}",
                nom=f"Pagination {index:02}",
                clan="Humains",
            )
            for index in range(21)
        ])
        self.db.commit()

        first_page = liste_personnages(
            self.request(),
            clan="Humains",
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        second_page = liste_personnages(
            self.request(),
            clan="Humains",
            page=2,
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")

        self.assertIn("HUM-00", first_page)
        self.assertIn("HUM-19", first_page)
        self.assertNotIn("HUM-20", first_page)
        self.assertEqual(
            first_page.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
            .count("<tr>"),
            20,
        )
        self.assertLess(
            first_page.index(">HUM-00<"),
            first_page.index(">HUM-19<"),
        )
        self.assertIn("21 personnage", first_page)
        self.assertIn("Page 1 sur 2", first_page)
        self.assertIn("HUM-20", second_page)
        self.assertIn("Page 2 sur 2", second_page)

    def test_numeric_character_matricules_are_sorted_by_numeric_value(self):
        matricules = ["11", "2", "1210", "13", "1", "12"]
        self.db.add_all([
            Personnage(
                matricule=matricule,
                nom=f"Personnage {matricule}",
                clan="Humains",
            )
            for matricule in matricules
        ])
        self.db.commit()

        rendered = liste_personnages(
            self.request(),
            clan="Humains",
            administrateur=self.admin,
            db=self.db,
        ).body.decode("utf-8")
        rendered_matricule_positions = [
            rendered.index(f">{matricule}</a>")
            for matricule in ["1", "2", "11", "12", "13", "1210"]
        ]
        self.assertEqual(
            rendered_matricule_positions,
            sorted(rendered_matricule_positions),
        )

    def test_only_administrators_can_call_the_move_action(self):
        route = next(
            route
            for route in router.routes
            if getattr(route, "path", None)
            == "/api/personnages/{personnage_id}/position"
        )
        self.assertIn(
            exiger_admin,
            [dependency.call for dependency in route.dependant.dependencies],
        )
        with self.assertRaises(HTTPException) as raised:
            exiger_admin(self.player)
        self.assertEqual(raised.exception.status_code, 403)

    def test_move_controls_are_rendered_only_for_administrators(self):
        panel_template = templates.env.get_template(
            "_character_movement_panel.html"
        )
        selected_cell_template = templates.env.get_template(
            "_selected_cell_panel.html"
        )
        context = {
            "cartes": [self.terre_neutre],
            "show_character_occupant": True,
        }

        admin_panel = panel_template.render(
            utilisateur=SimpleNamespace(role="admin"),
            **context,
        )
        player_panel = panel_template.render(
            utilisateur=SimpleNamespace(role="coursier"),
            **context,
        )
        self.assertIn('data-can-move="true"', admin_panel)
        self.assertIn('id="character-movement-form"', admin_panel)
        self.assertIn('data-can-move="false"', player_panel)
        self.assertNotIn('id="character-movement-form"', player_panel)

        admin_details = selected_cell_template.render(
            utilisateur=SimpleNamespace(role="admin"),
            **context,
        )
        player_details = selected_cell_template.render(
            utilisateur=SimpleNamespace(role="coursier"),
            **context,
        )
        self.assertIn('data-can-view-character="true"', admin_details)
        self.assertIn('data-can-view-character="false"', player_details)


if __name__ == "__main__":
    unittest.main()

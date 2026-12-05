"""Add character positions and initialize the four world maps.

Revision ID: 0012_character_positions_maps
Revises: 0011_assignment_date
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "0012_character_positions_maps"
down_revision = "0011_assignment_date"
branch_labels = None
depends_on = None


def _prepare_map(connection, code, name, largeur, hauteur):
    cartes = sa.table(
        "cartes",
        sa.column("id", sa.Integer()),
        sa.column("code", sa.String(length=40)),
        sa.column("nom", sa.String(length=100)),
        sa.column("largeur", sa.Integer()),
        sa.column("hauteur", sa.Integer()),
    )
    cases = sa.table(
        "cases_carte",
        sa.column("carte_id", sa.Integer()),
        sa.column("x", sa.Integer()),
        sa.column("y", sa.Integer()),
        sa.column("terrain_code", sa.String(length=40)),
        sa.column("variant", sa.Integer()),
    )
    carte_id = connection.execute(
        sa.select(cartes.c.id).where(cartes.c.code == code)
    ).scalar_one_or_none()
    if carte_id is None:
        connection.execute(
            cartes.insert().values(
                code=code,
                nom=name,
                largeur=largeur,
                hauteur=hauteur,
            )
        )
        carte_id = connection.execute(
            sa.select(cartes.c.id).where(cartes.c.code == code)
        ).scalar_one()

    coordinates = connection.execute(
        sa.select(cases.c.x, cases.c.y).where(cases.c.carte_id == carte_id)
    ).all()
    outside = [
        (x, y)
        for x, y in coordinates
        if x < 0 or x >= largeur or y < 0 or y >= hauteur
    ]
    if outside:
        raise RuntimeError(
            f"Migration interrompue : la carte {name} contient une case "
            f"hors limites ({outside[0]}). Aucune case existante n'a été supprimée."
        )

    connection.execute(
        cartes.update()
        .where(cartes.c.id == carte_id)
        .values(nom=name, largeur=largeur, hauteur=hauteur)
    )
    existing = set(coordinates)
    missing = [
        {
            "carte_id": carte_id,
            "x": x,
            "y": y,
            "terrain_code": "plain",
            "variant": 1,
        }
        for x in range(largeur)
        for y in range(hauteur)
        if (x, y) not in existing
    ]
    if missing:
        op.bulk_insert(cases, missing)


def upgrade():
    op.add_column(
        "personnages",
        sa.Column("coord_x", sa.Integer(), nullable=True)
    )
    op.add_column(
        "personnages",
        sa.Column("coord_y", sa.Integer(), nullable=True)
    )
    op.add_column(
        "personnages",
        sa.Column("carte_id", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "fk_personnages_carte_id_cartes",
        "personnages",
        "cartes",
        ["carte_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_personnages_coordonnees_completes",
        "personnages",
        "(coord_x IS NULL AND coord_y IS NULL AND carte_id IS NULL) OR "
        "(coord_x IS NOT NULL AND coord_y IS NOT NULL AND carte_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_personnages_coordonnees_non_negatives",
        "personnages",
        "(coord_x IS NULL OR coord_x >= 0) AND "
        "(coord_y IS NULL OR coord_y >= 0)",
    )

    connection = op.get_bind()
    cartes = sa.table(
        "cartes",
        sa.column("code", sa.String(length=40)),
        sa.column("nom", sa.String(length=100)),
        sa.column("largeur", sa.Integer()),
        sa.column("hauteur", sa.Integer()),
    )
    connection.execute(
        cartes.update()
        .where(cartes.c.code == "terres_neutres")
        .values(nom="Terres Neutres", largeur=100, hauteur=100)
    )
    connection.execute(
        cartes.update()
        .where(cartes.c.code == "enfer")
        .values(nom="Enfers", largeur=36, hauteur=36)
    )
    _prepare_map(connection, "paradis", "Paradis", 36, 36)
    _prepare_map(connection, "limbes", "Limbes", 36, 36)


def downgrade():
    op.drop_constraint(
        "ck_personnages_coordonnees_non_negatives",
        "personnages",
        type_="check",
    )
    op.drop_constraint(
        "ck_personnages_coordonnees_completes",
        "personnages",
        type_="check",
    )
    op.drop_constraint(
        "fk_personnages_carte_id_cartes",
        "personnages",
        type_="foreignkey",
    )
    with op.batch_alter_table("personnages") as batch_op:
        batch_op.drop_column("carte_id")
        batch_op.drop_column("coord_y")
        batch_op.drop_column("coord_x")

    cartes = sa.table(
        "cartes",
        sa.column("code", sa.String(length=40)),
        sa.column("nom", sa.String(length=100)),
        sa.column("largeur", sa.Integer()),
        sa.column("hauteur", sa.Integer()),
    )
    op.get_bind().execute(
        cartes.update()
        .where(cartes.c.code == "terres_neutres")
        .values(nom="Terres Neutres", largeur=100, hauteur=100)
    )
    op.get_bind().execute(
        cartes.update()
        .where(cartes.c.code == "enfer")
        .values(nom="Enfer", largeur=36, hauteur=36)
    )
    op.get_bind().execute(
        cartes.update()
        .where(cartes.c.code.in_(("paradis", "limbes")))
        .values(largeur=100, hauteur=100)
    )

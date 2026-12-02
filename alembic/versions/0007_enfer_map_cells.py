"""Set up the Enfer map as a 36 by 36 editable map.

Revision ID: 0007_enfer_map_cells
Revises: 0006_affectation_statuses
Create Date: 2026-12-02
"""
from alembic import op
import sqlalchemy as sa


revision = "0007_enfer_map_cells"
down_revision = "0006_affectation_statuses"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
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
        sa.select(cartes.c.id).where(cartes.c.code == "enfer")
    ).scalar_one_or_none()
    if carte_id is None:
        connection.execute(
            cartes.insert().values(
                code="enfer",
                nom="Enfer",
                largeur=36,
                hauteur=36,
            )
        )
        carte_id = connection.execute(
            sa.select(cartes.c.id).where(cartes.c.code == "enfer")
        ).scalar_one()

    coordonnees_existantes = connection.execute(
        sa.select(cases.c.x, cases.c.y).where(cases.c.carte_id == carte_id)
    ).all()
    hors_limites = [
        (x, y)
        for x, y in coordonnees_existantes
        if x < 0 or x >= 36 or y < 0 or y >= 36
    ]
    if hors_limites:
        raise RuntimeError(
            "Migration interrompue : des cases de la carte Enfer sont "
            f"hors des nouvelles dimensions de 36 × 36 ({hors_limites[0]}). "
            "Aucune case existante n'a été supprimée."
        )

    connection.execute(
        cartes.update()
        .where(cartes.c.id == carte_id)
        .values(nom="Enfer", largeur=36, hauteur=36)
    )

    coordonnees_existantes = set(coordonnees_existantes)
    cases_manquantes = [
        {
            "carte_id": carte_id,
            "x": x,
            "y": y,
            "terrain_code": "plain",
            "variant": 1,
        }
        for x in range(36)
        for y in range(36)
        if (x, y) not in coordonnees_existantes
    ]
    if cases_manquantes:
        op.bulk_insert(cases, cases_manquantes)


def downgrade():
    cartes = sa.table(
        "cartes",
        sa.column("code", sa.String(length=40)),
        sa.column("largeur", sa.Integer()),
        sa.column("hauteur", sa.Integer()),
    )
    op.get_bind().execute(
        cartes.update()
        .where(cartes.c.code == "enfer")
        .values(largeur=100, hauteur=100)
    )

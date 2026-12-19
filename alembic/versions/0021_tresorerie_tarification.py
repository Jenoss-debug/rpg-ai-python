"""Add treasury, courier balances, and pricing parameters.

Revision ID: 0021_tresorerie_tarification
Revises: 0020_portail_character_clan
"""
from alembic import op
import sqlalchemy as sa


revision = "0021_tresorerie_tarification"
down_revision = "0020_portail_character_clan"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "personnages",
        sa.Column("po", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_personnages_po_non_negatif",
        "personnages",
        "po >= 0",
    )

    op.create_table(
        "tresorerie",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("solde_po", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("nom", name="uq_tresorerie_nom"),
        sa.CheckConstraint("solde_po >= 0", name="ck_tresorerie_solde_non_negatif"),
    )
    op.create_table(
        "parametres_tarification",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("premier_colis", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("supplement_deuxieme_colis", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("supplement_troisieme_colis", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("pm_par_po", sa.Integer(), nullable=False, server_default="3"),
        sa.UniqueConstraint("nom", name="uq_parametres_tarification_nom"),
        sa.CheckConstraint("premier_colis >= 0", name="ck_tarif_premier_colis_non_negatif"),
        sa.CheckConstraint(
            "supplement_deuxieme_colis >= 0",
            name="ck_tarif_deuxieme_colis_non_negatif",
        ),
        sa.CheckConstraint(
            "supplement_troisieme_colis >= 0",
            name="ck_tarif_troisieme_colis_non_negatif",
        ),
        sa.CheckConstraint("pm_par_po > 0", name="ck_tarif_pm_par_po_positif"),
    )

    op.bulk_insert(
        sa.table(
            "tresorerie",
            sa.column("nom", sa.String()),
            sa.column("solde_po", sa.Integer()),
        ),
        [{"nom": "Trésor de faction Médiéval Relais", "solde_po": 0}],
    )
    op.bulk_insert(
        sa.table(
            "parametres_tarification",
            sa.column("nom", sa.String()),
            sa.column("premier_colis", sa.Integer()),
            sa.column("supplement_deuxieme_colis", sa.Integer()),
            sa.column("supplement_troisieme_colis", sa.Integer()),
            sa.column("pm_par_po", sa.Integer()),
        ),
        [{
            "nom": "Médiéval Relais",
            "premier_colis": 8,
            "supplement_deuxieme_colis": 4,
            "supplement_troisieme_colis": 3,
            "pm_par_po": 3,
        }],
    )


def downgrade():
    op.drop_table("parametres_tarification")
    op.drop_table("tresorerie")
    op.drop_constraint(
        "ck_personnages_po_non_negatif",
        "personnages",
        type_="check",
    )
    op.drop_column("personnages", "po")

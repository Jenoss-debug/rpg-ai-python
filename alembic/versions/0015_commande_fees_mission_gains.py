"""Add order fee fields, quote status, and mission gains.

Revision ID: 0015_commande_fees_mission_gains
Revises: 0014_commande_shipping_fee
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa


revision = "0015_commande_fees_mission_gains"
down_revision = "0014_commande_shipping_fee"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "commandes",
        sa.Column("frais_course_base", sa.Integer(), nullable=True)
    )
    op.add_column(
        "commandes",
        sa.Column("frais_distance", sa.Integer(), nullable=True)
    )
    op.create_check_constraint(
        "ck_commandes_frais_course_base",
        "commandes",
        "frais_course_base IS NULL OR frais_course_base >= 0"
    )
    op.create_check_constraint(
        "ck_commandes_frais_distance",
        "commandes",
        "frais_distance IS NULL OR frais_distance >= 0"
    )

    op.drop_constraint(
        "ck_commandes_statut",
        "commandes",
        type_="check"
    )
    op.create_check_constraint(
        "ck_commandes_statut",
        "commandes",
        "statut IN ('en_attente', 'devis_envoye', 'confiee', "
        "'refusee', 'terminee', 'perdue')"
    )

    op.add_column(
        "missions",
        sa.Column("gains", sa.Integer(), nullable=True)
    )


def downgrade():
    op.drop_column("missions", "gains")

    op.execute(
        "UPDATE commandes SET statut = 'en_attente' "
        "WHERE statut = 'devis_envoye'"
    )
    op.drop_constraint(
        "ck_commandes_statut",
        "commandes",
        type_="check"
    )
    op.create_check_constraint(
        "ck_commandes_statut",
        "commandes",
        "statut IN ('en_attente', 'confiee', 'refusee', 'terminee', 'perdue')"
    )

    op.drop_constraint(
        "ck_commandes_frais_distance",
        "commandes",
        type_="check"
    )
    op.drop_constraint(
        "ck_commandes_frais_course_base",
        "commandes",
        type_="check"
    )
    op.drop_column("commandes", "frais_distance")
    op.drop_column("commandes", "frais_course_base")

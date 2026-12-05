"""Add an optional delivery fee to orders.

Revision ID: 0014_commande_shipping_fee
Revises: 0013_commandes
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "0014_commande_shipping_fee"
down_revision = "0013_commandes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "commandes",
        sa.Column("frais_livraison", sa.Integer(), nullable=True)
    )
    op.create_check_constraint(
        "ck_commandes_frais_livraison",
        "commandes",
        "frais_livraison IS NULL OR frais_livraison >= 0"
    )


def downgrade():
    op.drop_constraint(
        "ck_commandes_frais_livraison",
        "commandes",
        type_="check"
    )
    op.drop_column("commandes", "frais_livraison")

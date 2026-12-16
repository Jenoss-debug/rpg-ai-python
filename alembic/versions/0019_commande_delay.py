"""Add estimated delivery delay to orders.

Revision ID: 0019_commande_delay
Revises: 0018_character_portraits
"""
from alembic import op
import sqlalchemy as sa


revision = "0019_commande_delay"
down_revision = "0018_character_portraits"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "commandes",
        sa.Column("delai_estime", sa.Text(), nullable=True)
    )


def downgrade():
    op.drop_column("commandes", "delai_estime")

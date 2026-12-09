"""Add character clan, level, faction and portrait fields.

Revision ID: 0018_character_portraits
Revises: 0017_public_order_tracking
"""
from alembic import op
import sqlalchemy as sa


revision = "0018_character_portraits"
down_revision = "0017_public_order_tracking"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("personnages", sa.Column("clan", sa.String(length=20), nullable=True))
    op.add_column("personnages", sa.Column("niveau", sa.Integer(), nullable=True))
    op.add_column("personnages", sa.Column("faction", sa.String(length=100), nullable=True))
    op.add_column("personnages", sa.Column("image_url", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_personnages_clan",
        "personnages",
        "clan IS NULL OR clan IN ('Humains', 'Démons', 'Anges', 'Parias')",
    )
    op.create_check_constraint(
        "ck_personnages_niveau",
        "personnages",
        "niveau IS NULL OR (niveau BETWEEN 1 AND 15)",
    )


def downgrade():
    op.drop_constraint("ck_personnages_niveau", "personnages", type_="check")
    op.drop_constraint("ck_personnages_clan", "personnages", type_="check")
    op.drop_column("personnages", "image_url")
    op.drop_column("personnages", "faction")
    op.drop_column("personnages", "niveau")
    op.drop_column("personnages", "clan")

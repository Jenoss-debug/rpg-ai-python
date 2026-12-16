"""Allow the Portail character clan.

Revision ID: 0020_portail_character_clan
Revises: 0019_commande_delay
"""
from alembic import op


revision = "0020_portail_character_clan"
down_revision = "0019_commande_delay"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_personnages_clan", "personnages", type_="check")
    op.create_check_constraint(
        "ck_personnages_clan",
        "personnages",
        "clan IS NULL OR clan IN ('Humains', 'Démons', 'Anges', 'Parias', 'Portail')",
    )


def downgrade():
    op.drop_constraint("ck_personnages_clan", "personnages", type_="check")
    op.create_check_constraint(
        "ck_personnages_clan",
        "personnages",
        "clan IS NULL OR clan IN ('Humains', 'Démons', 'Anges', 'Parias')",
    )

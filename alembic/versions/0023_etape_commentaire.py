"""Add an optional comment to route steps."""

from alembic import op
import sqlalchemy as sa


revision = "0023_etape_commentaire"
down_revision = "0022_trajets_etapes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "etapes_trajets",
        sa.Column("commentaire", sa.String(length=300), nullable=True),
    )


def downgrade():
    op.drop_column("etapes_trajets", "commentaire")

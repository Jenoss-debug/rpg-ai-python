"""Add grouped quotation fields for delivery missions."""

from alembic import op
import sqlalchemy as sa


revision = "0024_groupped_quotation_fields"
down_revision = "0023_etape_commentaire"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "trajets",
        sa.Column("nombre_cases", sa.Integer(), nullable=True),
    )
    op.add_column(
        "trajets",
        sa.Column("pm_estimes", sa.Numeric(10, 2), nullable=True),
    )
    op.add_column(
        "commandes",
        sa.Column("instructions_livraison", sa.Text(), nullable=True),
    )


def downgrade():
    op.drop_column("commandes", "instructions_livraison")
    op.drop_column("trajets", "pm_estimes")
    op.drop_column("trajets", "nombre_cases")

"""Create independent announcements."""

from alembic import op
import sqlalchemy as sa


revision = "0026_annonces"
down_revision = "0025_delits"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "annonces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("titre", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("date_publication", sa.Date(), nullable=False),
        sa.Column("template", sa.String(length=100), nullable=True),
        sa.Column("illustration", sa.String(length=100), nullable=False),
        sa.Column(
            "statut",
            sa.String(length=20),
            server_default="brouillon",
            nullable=False,
        ),
        sa.CheckConstraint(
            "statut IN ('brouillon', 'publiee', 'archivee')",
            name="ck_annonces_statut",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_annonces_statut_date_publication",
        "annonces",
        ["statut", "date_publication"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_annonces_statut_date_publication",
        table_name="annonces",
    )
    op.drop_table("annonces")

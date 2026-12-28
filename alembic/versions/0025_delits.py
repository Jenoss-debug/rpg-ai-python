"""Create offenses linked to characters."""

from alembic import op
import sqlalchemy as sa


revision = "0025_delits"
down_revision = "0024_groupped_quotation_fields"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "delits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("personnage_id", sa.Integer(), nullable=False),
        sa.Column("intitule", sa.String(length=150), nullable=False),
        sa.Column("motif", sa.Text(), nullable=True),
        sa.Column("date_debut", sa.Date(), nullable=True),
        sa.Column("date_fin", sa.Date(), nullable=True),
        sa.Column("dedommagement_po", sa.Integer(), nullable=True),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.Column("note_interne", sa.Text(), nullable=True),
        sa.Column("statut", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "type IN ('agression_coursier', 'meurtre_coursier', "
            "'mauvais_payeur', 'autre')",
            name="ck_delits_type",
        ),
        sa.CheckConstraint(
            "statut IN ('brouillon', 'actif', 'acquitte', 'abandonne')",
            name="ck_delits_statut",
        ),
        sa.CheckConstraint(
            "dedommagement_po IS NULL OR dedommagement_po >= 0",
            name="ck_delits_dedommagement_non_negatif",
        ),
        sa.CheckConstraint(
            "date_debut IS NULL OR date_fin IS NULL OR date_fin >= date_debut",
            name="ck_delits_dates_coherentes",
        ),
        sa.ForeignKeyConstraint(
            ["personnage_id"],
            ["personnages.id"],
            name="fk_delits_personnage_id_personnages",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_delits_personnage_id",
        "delits",
        ["personnage_id"],
        unique=False,
    )


def downgrade():
    op.drop_index("ix_delits_personnage_id", table_name="delits")
    op.drop_table("delits")

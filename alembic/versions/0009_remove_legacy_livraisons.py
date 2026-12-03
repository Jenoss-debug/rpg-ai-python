"""Remove the legacy deliveries table.

Revision ID: 0009_remove_legacy_livraisons
Revises: 0008_metier_profiles
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa


revision = "0009_remove_legacy_livraisons"
down_revision = "0008_metier_profiles"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_index("ix_livraisons_coursier_id", table_name="livraisons")
    op.drop_table("livraisons")


def downgrade():
    op.create_table(
        "livraisons",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("reference", sa.String(length=30), nullable=False),
        sa.Column("nom_client", sa.String(length=100), nullable=True),
        sa.Column("destinataire", sa.String(length=100), nullable=False),
        sa.Column("secteur_depart", sa.String(length=100), nullable=False),
        sa.Column("secteur_arrivee", sa.String(length=100), nullable=False),
        sa.Column("coord_depart_x", sa.Integer(), nullable=True),
        sa.Column("coord_depart_y", sa.Integer(), nullable=True),
        sa.Column("coord_arrivee_x", sa.Integer(), nullable=True),
        sa.Column("coord_arrivee_y", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("recompense_po", sa.Integer(), nullable=False),
        sa.Column("statut", sa.String(length=20), nullable=False),
        sa.Column("coursier_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "recompense_po >= 0",
            name="ck_livraisons_recompense",
        ),
        sa.CheckConstraint(
            "statut IN ('a_preparer', 'en_cours', 'livree')",
            name="ck_livraisons_statut",
        ),
        sa.ForeignKeyConstraint(
            ["coursier_id"],
            ["utilisateurs.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reference"),
    )
    op.create_index(
        "ix_livraisons_coursier_id",
        "livraisons",
        ["coursier_id"],
        unique=False,
    )

"""Allow retaining characters and missions after deleting their creator.

Revision ID: 0010_nullable_user_attributions
Revises: 0009_remove_legacy_livraisons
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa


revision = "0010_nullable_user_attributions"
down_revision = "0009_remove_legacy_livraisons"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "personnages",
        "cree_par_utilisateur_id",
        existing_type=sa.Integer(),
        existing_nullable=False,
        nullable=True,
    )
    op.alter_column(
        "missions",
        "cree_par_utilisateur_id",
        existing_type=sa.Integer(),
        existing_nullable=False,
        nullable=True,
    )


def downgrade():
    connection = op.get_bind()
    references_vides = connection.execute(
        sa.text(
            "SELECT EXISTS ("
            "SELECT 1 FROM personnages "
            "WHERE cree_par_utilisateur_id IS NULL"
            ") OR EXISTS ("
            "SELECT 1 FROM missions "
            "WHERE cree_par_utilisateur_id IS NULL"
            ")"
        )
    ).scalar()
    if references_vides:
        raise RuntimeError(
            "Réattribuez les personnages et missions sans créateur "
            "avant d’annuler cette migration."
        )

    op.alter_column(
        "missions",
        "cree_par_utilisateur_id",
        existing_type=sa.Integer(),
        existing_nullable=True,
        nullable=False,
    )
    op.alter_column(
        "personnages",
        "cree_par_utilisateur_id",
        existing_type=sa.Integer(),
        existing_nullable=True,
        nullable=False,
    )

"""Add public order tracking and quote signing.

Revision ID: 0017_public_order_tracking
Revises: 0016_mission_gain_estimation
Create Date: 2026-12-07
"""
import secrets
import string

from alembic import op
import sqlalchemy as sa


revision = "0017_public_order_tracking"
down_revision = "0016_mission_gain_estimation"
branch_labels = None
depends_on = None


def _new_reference(used_references):
    alphabet = string.ascii_uppercase + string.digits
    while True:
        reference = "MR-" + "".join(
            secrets.choice(alphabet) for _ in range(8)
        )
        if reference not in used_references:
            return reference


def upgrade():
    op.add_column(
        "commandes",
        sa.Column("reference_commande", sa.String(length=11), nullable=True)
    )

    connection = op.get_bind()
    commandes = sa.table(
        "commandes",
        sa.column("id", sa.Integer()),
        sa.column("reference_commande", sa.String(length=11))
    )
    used_references = set()
    for commande_id in connection.execute(
        sa.select(commandes.c.id)
    ).scalars():
        reference = _new_reference(used_references)
        used_references.add(reference)
        connection.execute(
            commandes.update()
            .where(commandes.c.id == commande_id)
            .values(reference_commande=reference)
        )

    op.alter_column(
        "commandes",
        "reference_commande",
        existing_type=sa.String(length=11),
        nullable=False
    )
    op.create_unique_constraint(
        "uq_commandes_reference_commande",
        "commandes",
        ["reference_commande"]
    )
    op.add_column(
        "commandes",
        sa.Column("date_signature_devis", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "commandes",
        sa.Column("nombre_cases", sa.Integer(), nullable=True)
    )
    op.add_column(
        "commandes",
        sa.Column("pm_estimes", sa.Numeric(10, 2), nullable=True)
    )
    op.create_check_constraint(
        "ck_commandes_nombre_cases",
        "commandes",
        "nombre_cases IS NULL OR nombre_cases >= 0"
    )
    op.create_check_constraint(
        "ck_commandes_pm_estimes",
        "commandes",
        "pm_estimes IS NULL OR pm_estimes >= 0"
    )

    op.drop_constraint(
        "ck_commandes_statut",
        "commandes",
        type_="check"
    )
    op.create_check_constraint(
        "ck_commandes_statut",
        "commandes",
        "statut IN ('en_attente', 'devis_envoye', 'devis_signe', "
        "'confiee', 'refusee', 'terminee', 'perdue')"
    )


def downgrade():
    op.execute(
        "UPDATE commandes SET statut = 'devis_envoye' "
        "WHERE statut = 'devis_signe'"
    )
    op.drop_constraint(
        "ck_commandes_statut",
        "commandes",
        type_="check"
    )
    op.create_check_constraint(
        "ck_commandes_statut",
        "commandes",
        "statut IN ('en_attente', 'devis_envoye', 'confiee', "
        "'refusee', 'terminee', 'perdue')"
    )

    op.drop_constraint(
        "ck_commandes_pm_estimes",
        "commandes",
        type_="check"
    )
    op.drop_constraint(
        "ck_commandes_nombre_cases",
        "commandes",
        type_="check"
    )
    op.drop_column("commandes", "pm_estimes")
    op.drop_column("commandes", "nombre_cases")
    op.drop_column("commandes", "date_signature_devis")
    op.drop_constraint(
        "uq_commandes_reference_commande",
        "commandes",
        type_="unique"
    )
    op.drop_column("commandes", "reference_commande")

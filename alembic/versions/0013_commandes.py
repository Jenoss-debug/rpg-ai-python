"""Create customer orders.

Revision ID: 0013_commandes
Revises: 0012_character_positions_maps
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "0013_commandes"
down_revision = "0012_character_positions_maps"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "commandes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("numero_commande", sa.BigInteger(), nullable=False),
        sa.Column("intitule", sa.String(length=150), nullable=False),
        sa.Column("service", sa.String(length=30), nullable=False),
        sa.Column(
            "statut",
            sa.String(length=20),
            nullable=False,
            server_default="en_attente",
        ),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column(
            "date_demande",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("mission_id", sa.Integer(), nullable=True),
        sa.Column("nom_article", sa.String(length=200), nullable=True),
        sa.Column("montant_article", sa.Integer(), nullable=True),
        sa.Column("carte_id", sa.Integer(), nullable=True),
        sa.Column("coord_x", sa.Integer(), nullable=True),
        sa.Column("coord_y", sa.Integer(), nullable=True),
        sa.Column("mot_client", sa.Text(), nullable=True),
        sa.Column("coursier_id", sa.Integer(), nullable=True),
        sa.Column("date_prise_en_charge", sa.DateTime(timezone=True), nullable=True),
        sa.Column("date_cloture", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "service IN ('achat', 'course_objet', 'course_or', "
            "'revente_confiee', 'pret')",
            name="ck_commandes_service",
        ),
        sa.CheckConstraint(
            "statut IN ('en_attente', 'confiee', 'refusee', 'terminee', 'perdue')",
            name="ck_commandes_statut",
        ),
        sa.CheckConstraint(
            "montant_article IS NULL OR montant_article >= 0",
            name="ck_commandes_montant_article",
        ),
        sa.CheckConstraint(
            "(coord_x IS NULL AND coord_y IS NULL AND carte_id IS NULL) OR "
            "(coord_x IS NOT NULL AND coord_y IS NOT NULL "
            "AND carte_id IS NOT NULL)",
            name="ck_commandes_point_rendezvous_complet",
        ),
        sa.CheckConstraint(
            "(coord_x IS NULL OR coord_x >= 0) AND "
            "(coord_y IS NULL OR coord_y >= 0)",
            name="ck_commandes_coordonnees_non_negatives",
        ),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["clients.id"],
            name="fk_commandes_client_id_clients",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["mission_id"],
            ["missions.id"],
            name="fk_commandes_mission_id_missions",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["carte_id"],
            ["cartes.id"],
            name="fk_commandes_carte_id_cartes",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["coursier_id"],
            ["coursiers.id"],
            name="fk_commandes_coursier_id_coursiers",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "numero_commande",
            name="uq_commandes_numero_commande",
        ),
    )
    op.create_index("ix_commandes_client_id", "commandes", ["client_id"])
    op.create_index("ix_commandes_mission_id", "commandes", ["mission_id"])
    op.create_index("ix_commandes_coursier_id", "commandes", ["coursier_id"])
    op.create_index("ix_commandes_date_demande", "commandes", ["date_demande"])


def downgrade():
    op.drop_index("ix_commandes_date_demande", table_name="commandes")
    op.drop_index("ix_commandes_coursier_id", table_name="commandes")
    op.drop_index("ix_commandes_mission_id", table_name="commandes")
    op.drop_index("ix_commandes_client_id", table_name="commandes")
    op.drop_table("commandes")

"""Add an optional estimated gain to missions.

Revision ID: 0016_mission_gain_estimation
Revises: 0015_commande_fees_mission_gains
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa


revision = "0016_mission_gain_estimation"
down_revision = "0015_commande_fees_mission_gains"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "missions",
        sa.Column("estimation_gain", sa.Integer(), nullable=True)
    )


def downgrade():
    op.drop_column("missions", "estimation_gain")

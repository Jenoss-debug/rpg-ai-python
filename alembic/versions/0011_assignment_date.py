"""Add a date to courier mission assignments.

Revision ID: 0011_assignment_date
Revises: 0010_nullable_user_attributions
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa


revision = "0011_assignment_date"
down_revision = "0010_nullable_user_attributions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "affectations",
        sa.Column("date_affectation", sa.Date(), nullable=True)
    )
    op.execute(
        "UPDATE affectations "
        "SET date_affectation = DATE(created_at) "
        "WHERE date_affectation IS NULL"
    )
    op.alter_column(
        "affectations",
        "date_affectation",
        existing_type=sa.Date(),
        nullable=False,
        server_default=sa.func.current_date()
    )


def downgrade():
    op.drop_column("affectations", "date_affectation")

"""Add routes and route steps."""

from alembic import op
import sqlalchemy as sa


revision = "0022_trajets_etapes"
down_revision = "0021_tresorerie_tarification"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "trajets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mission_id", sa.Integer(), nullable=True),
        sa.Column("carte_id", sa.Integer(), nullable=True),
        sa.Column("nom", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["mission_id"], ["missions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["carte_id"], ["cartes.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("mission_id", name="uq_trajets_mission_id"),
    )
    op.create_index("ix_trajets_mission_id", "trajets", ["mission_id"])
    op.create_index("ix_trajets_carte_id", "trajets", ["carte_id"])

    op.create_table(
        "etapes_trajets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trajet_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("carte_id", sa.Integer(), nullable=False),
        sa.Column("x", sa.Integer(), nullable=False),
        sa.Column("y", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["trajet_id"], ["trajets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["carte_id"], ["cartes.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("trajet_id", "position", name="uq_etapes_trajets_trajet_position"),
        sa.CheckConstraint("x >= 0", name="ck_etapes_trajets_x_non_negatif"),
        sa.CheckConstraint("y >= 0", name="ck_etapes_trajets_y_non_negatif"),
        sa.CheckConstraint("position >= 0", name="ck_etapes_trajets_position_non_negative"),
    )
    op.create_index("ix_etapes_trajets_trajet_id", "etapes_trajets", ["trajet_id"])
    op.create_index("ix_etapes_trajets_carte_id", "etapes_trajets", ["carte_id"])

    op.create_table(
        "etapes_trajets_commandes",
        sa.Column("etape_id", sa.Integer(), nullable=False),
        sa.Column("commande_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["etape_id"], ["etapes_trajets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["commande_id"], ["commandes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("etape_id", "commande_id"),
    )


def downgrade():
    op.drop_table("etapes_trajets_commandes")
    op.drop_index("ix_etapes_trajets_carte_id", table_name="etapes_trajets")
    op.drop_index("ix_etapes_trajets_trajet_id", table_name="etapes_trajets")
    op.drop_table("etapes_trajets")
    op.drop_index("ix_trajets_mission_id", table_name="trajets")
    op.drop_index("ix_trajets_carte_id", table_name="trajets")
    op.drop_table("trajets")

"""Move character grades and mission participants to métier profiles.

Revision ID: 0008_metier_profiles
Revises: 0007_enfer_map_cells
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa


revision = "0008_metier_profiles"
down_revision = "0007_enfer_map_cells"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    op.create_table(
        "coursiers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("personnage_id", sa.Integer(), nullable=False),
        sa.Column("grade_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["personnage_id"],
            ["personnages.id"],
            name="fk_coursiers_personnage_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["grade_id"],
            ["grades.id"],
            name="fk_coursiers_grade_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "personnage_id",
            name="uq_coursiers_personnage_id",
        ),
    )
    op.create_index(
        "ix_coursiers_grade_id",
        "coursiers",
        ["grade_id"],
        unique=False,
    )
    op.create_table(
        "clients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("personnage_id", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["personnage_id"],
            ["personnages.id"],
            name="fk_clients_personnage_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "personnage_id",
            name="uq_clients_personnage_id",
        ),
    )

    op.execute(
        sa.text(
            "INSERT INTO coursiers (personnage_id, grade_id) "
            "SELECT id, grade_id FROM personnages WHERE grade_id IS NOT NULL"
        )
    )
    affectations_sans_coursier = connection.execute(
        sa.text(
            "SELECT count(*) "
            "FROM affectations AS affectation "
            "LEFT JOIN coursiers "
            "ON coursiers.personnage_id = affectation.personnage_id "
            "WHERE coursiers.id IS NULL"
        )
    ).scalar_one()
    if affectations_sans_coursier:
        op.get_context().config.print_stdout(
            "AVERTISSEMENT : "
            f"{affectations_sans_coursier} affectation(s) référence(nt) "
            "un personnage sans grade. Elles resteront conservées comme "
            "affectations historiques, sans profil Coursier."
        )

    op.add_column(
        "affectations",
        sa.Column("coursier_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_affectations_coursier_id",
        "affectations",
        "coursiers",
        ["coursier_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.alter_column(
        "affectations",
        "personnage_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.execute(
        sa.text(
            "UPDATE affectations "
            "SET coursier_id = ("
            "    SELECT coursiers.id "
            "    FROM coursiers "
            "    WHERE coursiers.personnage_id = affectations.personnage_id"
            "), personnage_id = NULL "
            "WHERE EXISTS ("
            "    SELECT 1 "
            "    FROM coursiers "
            "    WHERE coursiers.personnage_id = affectations.personnage_id"
            ")"
        )
    )
    op.create_unique_constraint(
        "uq_affectations_mission_coursier",
        "affectations",
        ["mission_id", "coursier_id"],
    )
    op.create_check_constraint(
        "ck_affectations_participant",
        "affectations",
        "(coursier_id IS NOT NULL AND personnage_id IS NULL) OR "
        "(coursier_id IS NULL AND personnage_id IS NOT NULL)",
    )
    op.create_index(
        "ix_affectations_coursier_id",
        "affectations",
        ["coursier_id"],
        unique=False,
    )

    op.add_column(
        "missions",
        sa.Column("client_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_missions_client_id",
        "missions",
        "clients",
        ["client_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_missions_client_id",
        "missions",
        ["client_id"],
        unique=False,
    )

    op.alter_column(
        "personnages",
        "utilisateur_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.drop_index("ix_personnages_grade_id", table_name="personnages")
    op.drop_constraint(
        "personnages_grade_id_fkey",
        "personnages",
        type_="foreignkey",
    )
    op.drop_column("personnages", "grade_id")


def downgrade():
    connection = op.get_bind()
    clients_exist = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM clients)")
    ).scalar()
    mission_clients_exist = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM missions WHERE client_id IS NOT NULL)")
    ).scalar()
    personnages_sans_compte = connection.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM personnages WHERE utilisateur_id IS NULL)")
    ).scalar()
    if clients_exist or mission_clients_exist or personnages_sans_compte:
        raise RuntimeError(
            "Downgrade refusé : des profils Client, des missions liées à un "
            "Client ou des personnages sans compte existent. Ces données "
            "doivent être traitées avant de revenir à la révision précédente."
        )

    op.add_column(
        "personnages",
        sa.Column("grade_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "personnages_grade_id_fkey",
        "personnages",
        "grades",
        ["grade_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_personnages_grade_id",
        "personnages",
        ["grade_id"],
        unique=False,
    )
    op.execute(
        sa.text(
            "UPDATE personnages "
            "SET grade_id = ("
            "    SELECT coursiers.grade_id "
            "    FROM coursiers "
            "    WHERE coursiers.personnage_id = personnages.id"
            ") "
            "WHERE EXISTS ("
            "    SELECT 1 "
            "    FROM coursiers "
            "    WHERE coursiers.personnage_id = personnages.id"
            ")"
        )
    )

    op.drop_constraint(
        "ck_affectations_participant",
        "affectations",
        type_="check",
    )
    op.execute(
        sa.text(
            "UPDATE affectations "
            "SET personnage_id = ("
            "    SELECT coursiers.personnage_id "
            "    FROM coursiers "
            "    WHERE coursiers.id = affectations.coursier_id"
            "), coursier_id = NULL "
            "WHERE coursier_id IS NOT NULL"
        )
    )
    op.drop_index("ix_affectations_coursier_id", table_name="affectations")
    op.drop_constraint(
        "uq_affectations_mission_coursier",
        "affectations",
        type_="unique",
    )
    op.drop_constraint(
        "fk_affectations_coursier_id",
        "affectations",
        type_="foreignkey",
    )
    op.drop_column("affectations", "coursier_id")
    op.alter_column(
        "affectations",
        "personnage_id",
        existing_type=sa.Integer(),
        nullable=False,
    )

    op.drop_index("ix_missions_client_id", table_name="missions")
    op.drop_constraint(
        "fk_missions_client_id",
        "missions",
        type_="foreignkey",
    )
    op.drop_column("missions", "client_id")

    op.drop_table("clients")
    op.drop_index("ix_coursiers_grade_id", table_name="coursiers")
    op.drop_table("coursiers")
    op.alter_column(
        "personnages",
        "utilisateur_id",
        existing_type=sa.Integer(),
        nullable=False,
    )

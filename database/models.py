
from __future__ import annotations

import secrets
import string
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base


def generer_reference_commande() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "MR-" + "".join(secrets.choice(alphabet) for _ in range(8))


class Carte(Base):
    __tablename__ = "cartes"

    __table_args__ = (
        CheckConstraint(
            "largeur > 0 AND hauteur > 0",
            name="ck_cartes_dimensions_positives"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    largeur: Mapped[int] = mapped_column(Integer, nullable=False)
    hauteur: Mapped[int] = mapped_column(Integer, nullable=False)

    cases: Mapped[list[CaseCarte]] = relationship(
        back_populates="carte",
        cascade="all, delete-orphan",
        passive_deletes=True
    )
    missions: Mapped[list[Mission]] = relationship(back_populates="carte")
    commandes: Mapped[list[Commande]] = relationship(back_populates="carte")


class CaseCarte(Base):
    __tablename__ = "cases_carte"

    __table_args__ = (
        UniqueConstraint(
            "carte_id",
            "x",
            "y",
            name="uq_cases_carte_carte_id_x_y"
        ),
        CheckConstraint("x >= 0", name="ck_cases_carte_x_non_negatif"),
        CheckConstraint("y >= 0", name="ck_cases_carte_y_non_negatif"),
        CheckConstraint(
            "variant BETWEEN 1 AND 4",
            name="ck_cases_carte_variant"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    carte_id: Mapped[int] = mapped_column(
        ForeignKey("cartes.id", ondelete="CASCADE"),
        nullable=False
    )
    x: Mapped[int] = mapped_column(Integer, nullable=False)
    y: Mapped[int] = mapped_column(Integer, nullable=False)
    terrain_code: Mapped[str] = mapped_column(String(40), nullable=False)
    variant: Mapped[int] = mapped_column(Integer, nullable=False)

    carte: Mapped[Carte] = relationship(back_populates="cases")


class Utilisateur(Base):

    __tablename__ = "utilisateurs"

    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'coursier')",
            name="ck_utilisateurs_role"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="coursier"
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    personnages: Mapped[list[Personnage]] = relationship(
        back_populates="compte",
        foreign_keys="Personnage.utilisateur_id"
    )
    personnages_crees: Mapped[list[Personnage]] = relationship(
        back_populates="createur",
        foreign_keys="Personnage.cree_par_utilisateur_id"
    )


class Tresorerie(Base):
    __tablename__ = "tresorerie"

    __table_args__ = (
        UniqueConstraint("nom", name="uq_tresorerie_nom"),
        CheckConstraint(
            "solde_po >= 0",
            name="ck_tresorerie_solde_non_negatif",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    solde_po: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )


class ParametresTarification(Base):
    __tablename__ = "parametres_tarification"

    __table_args__ = (
        UniqueConstraint("nom", name="uq_parametres_tarification_nom"),
        CheckConstraint(
            "premier_colis >= 0",
            name="ck_tarif_premier_colis_non_negatif",
        ),
        CheckConstraint(
            "supplement_deuxieme_colis >= 0",
            name="ck_tarif_deuxieme_colis_non_negatif",
        ),
        CheckConstraint(
            "supplement_troisieme_colis >= 0",
            name="ck_tarif_troisieme_colis_non_negatif",
        ),
        CheckConstraint(
            "pm_par_po > 0",
            name="ck_tarif_pm_par_po_positif",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    premier_colis: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=8,
        server_default="8",
    )
    supplement_deuxieme_colis: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=4,
        server_default="4",
    )
    supplement_troisieme_colis: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default="3",
    )
    pm_par_po: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default="3",
    )


class Grade(Base):
    __tablename__ = "grades"

    __table_args__ = (
        CheckConstraint("rang BETWEEN 1 AND 5", name="ck_grades_rang"),
        UniqueConstraint("rang", name="uq_grades_rang"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    rang: Mapped[int] = mapped_column(Integer, nullable=False)

    coursiers: Mapped[list[Coursier]] = relationship(
        back_populates="grade"
    )
    missions_autorisees: Mapped[list[Mission]] = relationship(
        secondary="mission_grades",
        back_populates="grades_autorises"
    )


class Coursier(Base):
    __tablename__ = "coursiers"

    __table_args__ = (
        Index("ix_coursiers_grade_id", "grade_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    personnage_id: Mapped[int] = mapped_column(
        ForeignKey("personnages.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False
    )
    grade_id: Mapped[int] = mapped_column(
        ForeignKey("grades.id", ondelete="RESTRICT"),
        nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    personnage: Mapped[Personnage] = relationship(
        back_populates="coursier"
    )
    grade: Mapped[Grade] = relationship(back_populates="coursiers")
    affectations: Mapped[list[Affectation]] = relationship(
        back_populates="coursier"
    )
    commandes: Mapped[list[Commande]] = relationship(back_populates="coursier")


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    personnage_id: Mapped[int] = mapped_column(
        ForeignKey("personnages.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    personnage: Mapped[Personnage] = relationship(
        back_populates="client"
    )
    missions: Mapped[list[Mission]] = relationship(back_populates="client")
    commandes: Mapped[list[Commande]] = relationship(back_populates="client")


class Secteur(Base):
    __tablename__ = "secteurs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    missions: Mapped[list[Mission]] = relationship(
        back_populates="secteur",
        foreign_keys="Mission.secteur_id"
    )

class TypeMission(Base):
    __tablename__ = "types_missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    actif: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true"
    )

    missions: Mapped[list[Mission]] = relationship(back_populates="type_mission")


mission_grades = Table(
    "mission_grades",
    Base.metadata,
    Column(
        "mission_id",
        ForeignKey("missions.id", ondelete="CASCADE"),
        primary_key=True
    ),
    Column(
        "grade_id",
        ForeignKey("grades.id", ondelete="RESTRICT"),
        primary_key=True
    ),
)


etapes_trajets_commandes = Table(
    "etapes_trajets_commandes",
    Base.metadata,
    Column(
        "etape_id",
        ForeignKey("etapes_trajets.id", ondelete="CASCADE"),
        primary_key=True
    ),
    Column(
        "commande_id",
        ForeignKey("commandes.id", ondelete="CASCADE"),
        primary_key=True
    ),
)


class Personnage(Base):
    __tablename__ = "personnages"

    __table_args__ = (
        Index("ix_personnages_utilisateur_id", "utilisateur_id"),
        CheckConstraint("po >= 0", name="ck_personnages_po_non_negatif"),
        CheckConstraint(
            "clan IS NULL OR clan IN ('Humains', 'Démons', 'Anges', 'Parias', 'Portail')",
            name="ck_personnages_clan"
        ),
        CheckConstraint(
            "niveau IS NULL OR (niveau BETWEEN 1 AND 15)",
            name="ck_personnages_niveau"
        ),
        CheckConstraint(
            "(coord_x IS NULL AND coord_y IS NULL AND carte_id IS NULL) OR "
            "(coord_x IS NOT NULL AND coord_y IS NOT NULL "
            "AND carte_id IS NOT NULL)",
            name="ck_personnages_coordonnees_completes"
        ),
        CheckConstraint(
            "(coord_x IS NULL OR coord_x >= 0) AND "
            "(coord_y IS NULL OR coord_y >= 0)",
            name="ck_personnages_coordonnees_non_negatives"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    matricule: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    utilisateur_id: Mapped[int | None] = mapped_column(
        ForeignKey("utilisateurs.id", ondelete="RESTRICT"),
        nullable=True
    )
    cree_par_utilisateur_id: Mapped[int | None] = mapped_column(
        ForeignKey("utilisateurs.id", ondelete="RESTRICT"),
        nullable=True
    )
    coord_x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    coord_y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    carte_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "cartes.id",
            name="fk_personnages_carte_id_cartes",
            ondelete="RESTRICT"
        ),
        nullable=True
    )
    clan: Mapped[str | None] = mapped_column(String(20), nullable=True)
    niveau: Mapped[int | None] = mapped_column(Integer, nullable=True)
    faction: Mapped[str | None] = mapped_column(String(100), nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    po: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    compte: Mapped[Utilisateur | None] = relationship(
        back_populates="personnages",
        foreign_keys=[utilisateur_id]
    )
    createur: Mapped[Utilisateur | None] = relationship(
        back_populates="personnages_crees",
        foreign_keys=[cree_par_utilisateur_id]
    )
    carte: Mapped[Carte | None] = relationship(foreign_keys=[carte_id])
    coursier: Mapped[Coursier | None] = relationship(
        back_populates="personnage",
        uselist=False
    )
    client: Mapped[Client | None] = relationship(
        back_populates="personnage",
        uselist=False
    )
    affectations_historiques: Mapped[list[Affectation]] = relationship(
        back_populates="personnage_historique",
        foreign_keys="Affectation.personnage_historique_id"
    )
    affectations_comme_recrue: Mapped[list[Affectation]] = relationship(
        back_populates="recrue",
        foreign_keys="Affectation.recrue_personnage_id"
    )
    delits: Mapped[list[Delit]] = relationship(back_populates="personnage")


class Delit(Base):
    __tablename__ = "delits"

    __table_args__ = (
        CheckConstraint(
            "type IN ('agression_coursier', 'meurtre_coursier', "
            "'mauvais_payeur', 'autre')",
            name="ck_delits_type"
        ),
        CheckConstraint(
            "statut IN ('brouillon', 'actif', 'acquitte', 'abandonne')",
            name="ck_delits_statut"
        ),
        CheckConstraint(
            "dedommagement_po IS NULL OR dedommagement_po >= 0",
            name="ck_delits_dedommagement_non_negatif"
        ),
        CheckConstraint(
            "date_debut IS NULL OR date_fin IS NULL OR date_fin >= date_debut",
            name="ck_delits_dates_coherentes"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    personnage_id: Mapped[int] = mapped_column(
        ForeignKey(
            "personnages.id",
            name="fk_delits_personnage_id_personnages",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True
    )
    intitule: Mapped[str] = mapped_column(String(150), nullable=False)
    motif: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_debut: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_fin: Mapped[date | None] = mapped_column(Date, nullable=True)
    dedommagement_po: Mapped[int | None] = mapped_column(Integer, nullable=True)
    type: Mapped[str] = mapped_column(String(30), nullable=False)
    note_interne: Mapped[str | None] = mapped_column(Text, nullable=True)
    statut: Mapped[str] = mapped_column(String(20), nullable=False)

    personnage: Mapped[Personnage] = relationship(back_populates="delits")


class Annonce(Base):
    __tablename__ = "annonces"

    __table_args__ = (
        CheckConstraint(
            "statut IN ('brouillon', 'publiee', 'archivee')",
            name="ck_annonces_statut",
        ),
        Index(
            "ix_annonces_statut_date_publication",
            "statut",
            "date_publication",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    titre: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_publication: Mapped[date] = mapped_column(Date, nullable=False)
    template: Mapped[str | None] = mapped_column(String(100), nullable=True)
    illustration: Mapped[str] = mapped_column(String(100), nullable=False)
    statut: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="brouillon",
        server_default="brouillon",
    )


class Mission(Base):
    __tablename__ = "missions"

    __table_args__ = (
        CheckConstraint(
            "statut IN ('brouillon', 'ouverte', 'en_cours', 'terminee', 'annulee')",
            name="ck_missions_statut"
        ),
        CheckConstraint(
            "recompense_po IS NULL OR recompense_po >= 0",
            name="ck_missions_recompense"
        ),
        Index("ix_missions_type_mission_id", "type_mission_id"),
        Index("ix_missions_secteur_id", "secteur_id"),
        Index("ix_missions_statut", "statut"),
        Index("ix_missions_carte_id", "carte_id"),
        Index("ix_missions_client_id", "client_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    titre: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    description_publique: Mapped[str | None] = mapped_column(Text, nullable=True)
    publique: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false"
    )
    type_mission_id: Mapped[int] = mapped_column(
        ForeignKey("types_missions.id", ondelete="RESTRICT"),
        nullable=False
    )
    secteur_id: Mapped[int | None] = mapped_column(
        ForeignKey("secteurs.id", ondelete="RESTRICT"),
        nullable=True
    )
    carte_id: Mapped[int] = mapped_column(
        ForeignKey("cartes.id", ondelete="RESTRICT"),
        nullable=False
    )
    client_id: Mapped[int | None] = mapped_column(
        ForeignKey("clients.id", ondelete="RESTRICT"),
        nullable=True
    )
    depart_x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    depart_y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    arrivee_x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    arrivee_y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimation_gain: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recompense_po: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gains: Mapped[int | None] = mapped_column(Integer, nullable=True)
    statut: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="brouillon",
        server_default="brouillon"
    )
    cree_par_utilisateur_id: Mapped[int | None] = mapped_column(
        ForeignKey("utilisateurs.id", ondelete="RESTRICT"),
        nullable=True
    )
    createur: Mapped[Utilisateur | None] = relationship(
        foreign_keys=[cree_par_utilisateur_id]
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    type_mission: Mapped[TypeMission] = relationship(back_populates="missions")
    secteur: Mapped[Secteur | None] = relationship(
        back_populates="missions",
        foreign_keys=[secteur_id]
    )
    carte: Mapped[Carte] = relationship(back_populates="missions")
    client: Mapped[Client | None] = relationship(back_populates="missions")
    grades_autorises: Mapped[list[Grade]] = relationship(
        secondary=mission_grades,
        back_populates="missions_autorisees"
    )
    affectations: Mapped[list[Affectation]] = relationship(
        back_populates="mission"
    )
    commandes: Mapped[list[Commande]] = relationship(back_populates="mission")
    trajet: Mapped["Trajet | None"] = relationship(
        back_populates="mission",
        uselist=False,
        cascade="save-update"
    )


class Trajet(Base):
    __tablename__ = "trajets"

    __table_args__ = (
        UniqueConstraint("mission_id", name="uq_trajets_mission_id"),
        Index("ix_trajets_mission_id", "mission_id"),
        Index("ix_trajets_carte_id", "carte_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mission_id: Mapped[int | None] = mapped_column(
        ForeignKey("missions.id", ondelete="RESTRICT"),
        nullable=True
    )
    carte_id: Mapped[int | None] = mapped_column(
        ForeignKey("cartes.id", ondelete="RESTRICT"),
        nullable=True
    )
    nom: Mapped[str | None] = mapped_column(String(150), nullable=True)
    nombre_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pm_estimes: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2),
        nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    mission: Mapped[Mission | None] = relationship(back_populates="trajet")
    carte: Mapped[Carte | None] = relationship()
    etapes: Mapped[list["EtapeTrajet"]] = relationship(
        back_populates="trajet",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EtapeTrajet.position"
    )


class EtapeTrajet(Base):
    __tablename__ = "etapes_trajets"

    __table_args__ = (
        UniqueConstraint(
            "trajet_id",
            "position",
            name="uq_etapes_trajets_trajet_position"
        ),
        Index("ix_etapes_trajets_trajet_id", "trajet_id"),
        Index("ix_etapes_trajets_carte_id", "carte_id"),
        CheckConstraint("position >= 0", name="ck_etapes_trajets_position_non_negative"),
        CheckConstraint("x >= 0", name="ck_etapes_trajets_x_non_negatif"),
        CheckConstraint("y >= 0", name="ck_etapes_trajets_y_non_negatif"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trajet_id: Mapped[int] = mapped_column(
        ForeignKey("trajets.id", ondelete="CASCADE"),
        nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    carte_id: Mapped[int] = mapped_column(
        ForeignKey("cartes.id", ondelete="RESTRICT"),
        nullable=False
    )
    x: Mapped[int] = mapped_column(Integer, nullable=False)
    y: Mapped[int] = mapped_column(Integer, nullable=False)
    commentaire: Mapped[str | None] = mapped_column(String(300), nullable=True)

    trajet: Mapped[Trajet] = relationship(back_populates="etapes")
    carte: Mapped[Carte] = relationship()
    commandes: Mapped[list["Commande"]] = relationship(
        secondary=etapes_trajets_commandes,
        back_populates="etapes"
    )


class Affectation(Base):
    __tablename__ = "affectations"

    __table_args__ = (
        CheckConstraint(
            "statut IN ('en_cours', 'terminee', 'revoquee')",
            name="ck_affectations_statut"
        ),
        CheckConstraint(
            "nb_livraisons_formation_validees IS NULL OR "
            "nb_livraisons_formation_validees BETWEEN 0 AND 3",
            name="ck_affectations_livraisons_formation"
        ),
        CheckConstraint(
            "prime_po IS NULL OR prime_po >= 0",
            name="ck_affectations_prime"
        ),
        UniqueConstraint(
            "mission_id",
            "personnage_id",
            name="uq_affectations_mission_personnage"
        ),
        UniqueConstraint(
            "mission_id",
            "coursier_id",
            name="uq_affectations_mission_coursier"
        ),
        CheckConstraint(
            "(coursier_id IS NOT NULL AND personnage_id IS NULL) OR "
            "(coursier_id IS NULL AND personnage_id IS NOT NULL)",
            name="ck_affectations_participant"
        ),
        Index("ix_affectations_personnage_id", "personnage_id"),
        Index("ix_affectations_coursier_id", "coursier_id"),
        Index("ix_affectations_recrue_personnage_id", "recrue_personnage_id"),
        Index("ix_affectations_statut", "statut"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mission_id: Mapped[int] = mapped_column(
        ForeignKey("missions.id", ondelete="RESTRICT"),
        nullable=False
    )
    personnage_historique_id: Mapped[int | None] = mapped_column(
        "personnage_id",
        ForeignKey("personnages.id", ondelete="RESTRICT"),
        nullable=True
    )
    coursier_id: Mapped[int | None] = mapped_column(
        ForeignKey("coursiers.id", ondelete="RESTRICT"),
        nullable=True
    )
    recrue_personnage_id: Mapped[int | None] = mapped_column(
        ForeignKey("personnages.id", ondelete="RESTRICT"),
        nullable=True
    )
    nb_livraisons_formation_validees: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )
    prime_po: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prime_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    statut: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="en_cours",
        server_default="en_cours"
    )
    date_affectation: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        default=date.today,
        server_default=func.current_date()
    )
    validee_par_utilisateur_id: Mapped[int | None] = mapped_column(
        ForeignKey("utilisateurs.id", ondelete="RESTRICT"),
        nullable=True
    )
    validee_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    mission: Mapped[Mission] = relationship(back_populates="affectations")
    personnage_historique: Mapped[Personnage | None] = relationship(
        back_populates="affectations_historiques",
        foreign_keys=[personnage_historique_id]
    )
    coursier: Mapped[Coursier | None] = relationship(
        back_populates="affectations",
        foreign_keys=[coursier_id]
    )
    recrue: Mapped[Personnage | None] = relationship(
        back_populates="affectations_comme_recrue",
        foreign_keys=[recrue_personnage_id]
    )


class Commande(Base):
    __tablename__ = "commandes"

    __table_args__ = (
        CheckConstraint(
            "service IN ('achat', 'course_objet', 'course_or', "
            "'revente_confiee', 'pret')",
            name="ck_commandes_service"
        ),
        CheckConstraint(
            "statut IN ('en_attente', 'devis_envoye', 'devis_signe', "
            "'confiee', 'refusee', 'terminee', 'perdue')",
            name="ck_commandes_statut"
        ),
        CheckConstraint(
            "montant_article IS NULL OR montant_article >= 0",
            name="ck_commandes_montant_article"
        ),
        CheckConstraint(
            "frais_livraison IS NULL OR frais_livraison >= 0",
            name="ck_commandes_frais_livraison"
        ),
        CheckConstraint(
            "frais_course_base IS NULL OR frais_course_base >= 0",
            name="ck_commandes_frais_course_base"
        ),
        CheckConstraint(
            "frais_distance IS NULL OR frais_distance >= 0",
            name="ck_commandes_frais_distance"
        ),
        CheckConstraint(
            "nombre_cases IS NULL OR nombre_cases >= 0",
            name="ck_commandes_nombre_cases"
        ),
        CheckConstraint(
            "pm_estimes IS NULL OR pm_estimes >= 0",
            name="ck_commandes_pm_estimes"
        ),
        CheckConstraint(
            "(coord_x IS NULL AND coord_y IS NULL AND carte_id IS NULL) OR "
            "(coord_x IS NOT NULL AND coord_y IS NOT NULL "
            "AND carte_id IS NOT NULL)",
            name="ck_commandes_point_rendezvous_complet"
        ),
        CheckConstraint(
            "(coord_x IS NULL OR coord_x >= 0) AND "
            "(coord_y IS NULL OR coord_y >= 0)",
            name="ck_commandes_coordonnees_non_negatives"
        ),
        UniqueConstraint(
            "numero_commande",
            name="uq_commandes_numero_commande"
        ),
        UniqueConstraint(
            "reference_commande",
            name="uq_commandes_reference_commande"
        ),
        Index("ix_commandes_client_id", "client_id"),
        Index("ix_commandes_mission_id", "mission_id"),
        Index("ix_commandes_coursier_id", "coursier_id"),
        Index("ix_commandes_date_demande", "date_demande"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference_commande: Mapped[str] = mapped_column(
        String(11),
        nullable=False,
        default=generer_reference_commande
    )
    numero_commande: Mapped[int] = mapped_column(BigInteger, nullable=False)
    intitule: Mapped[str] = mapped_column(String(150), nullable=False)
    service: Mapped[str] = mapped_column(String(30), nullable=False)
    statut: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="en_attente",
        server_default="en_attente"
    )
    client_id: Mapped[int] = mapped_column(
        ForeignKey("clients.id", ondelete="RESTRICT"),
        nullable=False
    )
    date_demande: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    mission_id: Mapped[int | None] = mapped_column(
        ForeignKey("missions.id", ondelete="RESTRICT"),
        nullable=True
    )
    nom_article: Mapped[str | None] = mapped_column(String(200), nullable=True)
    montant_article: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frais_course_base: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frais_distance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frais_livraison: Mapped[int | None] = mapped_column(Integer, nullable=True)
    carte_id: Mapped[int | None] = mapped_column(
        ForeignKey("cartes.id", ondelete="RESTRICT"),
        nullable=True
    )
    coord_x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    coord_y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mot_client: Mapped[str | None] = mapped_column(Text, nullable=True)
    coursier_id: Mapped[int | None] = mapped_column(
        ForeignKey("coursiers.id", ondelete="RESTRICT"),
        nullable=True
    )
    date_prise_en_charge: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    date_cloture: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    date_signature_devis: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
    nombre_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    delai_estime: Mapped[str | None] = mapped_column(Text, nullable=True)
    pm_estimes: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2),
        nullable=True
    )
    instructions_livraison: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    client: Mapped[Client] = relationship(back_populates="commandes")
    mission: Mapped[Mission | None] = relationship(back_populates="commandes")
    carte: Mapped[Carte | None] = relationship(back_populates="commandes")
    coursier: Mapped[Coursier | None] = relationship(back_populates="commandes")
    etapes: Mapped[list[EtapeTrajet]] = relationship(
        secondary=etapes_trajets_commandes,
        back_populates="commandes"
    )


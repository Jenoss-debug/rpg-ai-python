from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.map_config import CARTES_ADMINISTRABLES
from database.models import (
    Affectation,
    Carte,
    Client,
    Coursier,
    Mission,
    Personnage,
    Utilisateur
)
from dependencies.auth import (
    exiger_admin,
    exiger_acces_preparation_itineraires,
    exiger_coursier,
    peut_gerer_clients,
    peut_gerer_affectations,
    obtenir_utilisateur_connecte,
    peut_preparer_itineraires
)
from routers.templates import templates


router = APIRouter()
LIBELLES_STATUTS = {
    "en_cours": "En cours",
    "terminee": "Terminée",
    "revoquee": "Révoquée"
}


def _charger_missions_publiques_ouvertes(
    db: Session,
    limite: int | None = None
) -> list[dict[str, str | None]]:
    requete = (
        select(Mission.titre, Mission.description_publique)
        .where(
            Mission.publique.is_(True),
            Mission.statut == "ouverte"
        )
        .order_by(Mission.created_at.desc(), Mission.id.desc())
    )
    if limite is not None:
        requete = requete.limit(limite)
    lignes = db.execute(requete).mappings()
    return [
        {
            "titre": ligne["titre"],
            "description_publique": ligne["description_publique"]
        }
        for ligne in lignes
    ]


@router.get("/")
def accueil(
    request: Request,
    utilisateur: Utilisateur = Depends(obtenir_utilisateur_connecte),
    db: Session = Depends(get_db)
):
    peut_preparer = (
        utilisateur is not None
        and peut_preparer_itineraires(utilisateur, db)
    )
    peut_gerer = (
        utilisateur is not None
        and peut_gerer_affectations(utilisateur, db)
    )
    personnage_ba = db.scalar(
        select(Personnage).where(Personnage.matricule == "121")
    )

    return templates.TemplateResponse(
        request=request,
        name="public_home.html",
        context={
            "utilisateur": utilisateur,
            "afficher_logo_jeu": True,
            "peut_preparer_itineraires": peut_preparer,
            "peut_gerer_affectations": peut_gerer,
            "peut_gerer_clients": peut_gerer,
            "personnage_ba": personnage_ba,
            "missions": _charger_missions_publiques_ouvertes(db, limite=3)
        }
    )


@router.get("/annonces")
def annonces_publiques(
    request: Request,
    utilisateur: Utilisateur = Depends(obtenir_utilisateur_connecte),
    db: Session = Depends(get_db)
):
    peut_preparer = (
        utilisateur is not None
        and peut_preparer_itineraires(utilisateur, db)
    )
    peut_gerer = (
        utilisateur is not None
        and peut_gerer_affectations(utilisateur, db)
    )

    return templates.TemplateResponse(
        request=request,
        name="public_announcements.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": peut_preparer,
            "peut_gerer_affectations": peut_gerer,
            "peut_gerer_clients": peut_gerer,
            "missions": _charger_missions_publiques_ouvertes(db)
        }
    )


@router.get("/admin")
def tableau_admin(
    request: Request,
    utilisateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    nombre_joueurs = db.scalar(
        select(func.count()).select_from(Utilisateur).where(
            Utilisateur.role == "coursier"
        )
    )
    nombre_personnages = db.scalar(
        select(func.count()).select_from(Personnage)
    )
    nombre_coursiers = db.scalar(
        select(func.count()).select_from(Coursier)
    )
    nombre_clients = db.scalar(
        select(func.count()).select_from(Client)
    )
    nombre_missions = db.scalar(
        select(func.count()).select_from(Mission)
    )

    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={
            "utilisateur": utilisateur,
            "nombre_joueurs": nombre_joueurs,
            "nombre_personnages": nombre_personnages,
            "nombre_coursiers": nombre_coursiers,
            "nombre_clients": nombre_clients,
            "nombre_missions": nombre_missions,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True
        }
    )


@router.get("/coursier")
def tableau_coursier(
    request: Request,
    utilisateur: Utilisateur = Depends(exiger_coursier),
    db: Session = Depends(get_db)
):
    affectations = db.scalars(
        select(Affectation)
        .join(Coursier, Affectation.coursier_id == Coursier.id)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .options(selectinload(Affectation.mission))
        .where(Personnage.utilisateur_id == utilisateur.id)
        .order_by(Affectation.created_at.desc(), Affectation.id.desc())
    ).all()

    return templates.TemplateResponse(
        request=request,
        name="courier_dashboard.html",
        context={
            "utilisateur": utilisateur,
            "affectations": affectations,
            "libelles_statuts": LIBELLES_STATUTS,
            "peut_preparer_itineraires": peut_preparer_itineraires(
                utilisateur,
                db
            ),
            "peut_gerer_affectations": peut_gerer_affectations(
                utilisateur,
                db
            ),
            "peut_gerer_clients": peut_gerer_clients(
                utilisateur,
                db
            )
        }
    )


@router.get("/preparation-itineraires")
def preparation_itineraires(
    request: Request,
    utilisateur: Utilisateur = Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
    code: str = "terres_neutres"
):
    cartes = db.scalars(
        select(Carte)
        .where(Carte.code.in_(CARTES_ADMINISTRABLES))
        .order_by(Carte.nom)
    ).all()
    if code not in CARTES_ADMINISTRABLES:
        code = "terres_neutres"

    return templates.TemplateResponse(
        request=request,
        name="route_planner.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": True,
            "cartes": cartes,
            "carte_selectionnee": code,
            "peut_gerer_affectations": peut_gerer_affectations(
                utilisateur,
                db
            ),
            "peut_gerer_clients": peut_gerer_clients(
                utilisateur,
                db
            )
        }
    )

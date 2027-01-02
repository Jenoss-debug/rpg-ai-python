from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from database.annonce_config import url_illustration_annonce
from database.annonce_html import nettoyer_description_annonce
from database.connexion import get_db
from database.map_config import CARTES_ADMINISTRABLES
from database.models import (
    Affectation,
    Annonce,
    Carte,
    Client,
    Commande,
    Coursier,
    Delit,
    Grade,
    Mission,
    ParametresTarification,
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


def _charger_annonces_publiees(
    db: Session,
    limite: int | None = None
) -> list[dict[str, object]]:
    requete = (
        select(Annonce)
        .where(Annonce.statut == "publiee")
        .order_by(Annonce.date_publication.desc(), Annonce.id.desc())
    )
    if limite is not None:
        requete = requete.limit(limite)
    annonces = db.scalars(requete).all()
    return [
        {
            "id": annonce.id,
            "titre": annonce.titre,
            "description": nettoyer_description_annonce(
                annonce.description
            ),
            "date_publication": annonce.date_publication,
            "illustration_url": url_illustration_annonce(
                annonce.illustration
            ),
        }
        for annonce in annonces
    ]


def _charger_coursiers_publics(db: Session) -> list[dict[str, object]]:
    commandes_terminees = (
        select(
            Commande.coursier_id.label("coursier_id"),
            func.count(Commande.id).label("nombre_commandes_terminees"),
        )
        .where(
            Commande.statut == "terminee",
            Commande.coursier_id.is_not(None),
        )
        .group_by(Commande.coursier_id)
        .subquery()
    )
    resultat = db.execute(
        select(
            Personnage.nom,
            Personnage.matricule,
            Personnage.image_url,
            Grade.nom.label("grade"),
            func.coalesce(
                commandes_terminees.c.nombre_commandes_terminees,
                0,
            ).label("nombre_commandes_terminees"),
        )
        .select_from(Coursier)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .join(Grade, Coursier.grade_id == Grade.id)
        .outerjoin(
            commandes_terminees,
            commandes_terminees.c.coursier_id == Coursier.id,
        )
        .order_by(func.lower(Personnage.nom), Personnage.matricule)
    ).all()
    return [
        {
            "nom": ligne.nom,
            "matricule": ligne.matricule,
            "image_url": ligne.image_url,
            "grade": ligne.grade,
            "nombre_commandes_terminees": ligne.nombre_commandes_terminees,
        }
        for ligne in resultat
    ]


def _charger_personnages_liste_rouge(
    db: Session,
) -> list[dict[str, str]]:
    resultat = db.execute(
        select(Personnage.nom, Personnage.matricule)
        .where(
            select(Delit.id)
            .where(
                Delit.personnage_id == Personnage.id,
                Delit.statut == "actif",
            )
            .exists()
        )
        .order_by(func.lower(Personnage.nom), Personnage.matricule)
    ).all()
    return [
        {"nom": ligne.nom, "matricule": ligne.matricule}
        for ligne in resultat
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
    nombre_commandes_terminees = db.scalar(
        select(func.count()).select_from(Commande).where(
            Commande.statut == "terminee"
        )
    )
    parametres_tarification = db.scalar(
        select(ParametresTarification).order_by(ParametresTarification.id)
    )
    if not isinstance(nombre_commandes_terminees, int):
        nombre_commandes_terminees = 0

    return templates.TemplateResponse(
        request=request,
        name="public_home.html",
        context={
            "utilisateur": utilisateur,
            "nombre_commandes_terminees": nombre_commandes_terminees,
            "afficher_logo_jeu": True,
            "peut_preparer_itineraires": peut_preparer,
            "peut_gerer_affectations": peut_gerer,
            "peut_gerer_clients": peut_gerer,
            "personnage_ba": personnage_ba,
            "annonces": _charger_annonces_publiees(db, limite=3),
            "parametres_tarification": parametres_tarification,
            "coursiers_publics": _charger_coursiers_publics(db),
            "personnages_liste_rouge": _charger_personnages_liste_rouge(db),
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
    personnage_ba = db.scalar(
        select(Personnage).where(Personnage.matricule == "121")
    )

    return templates.TemplateResponse(
        request=request,
        name="public_announcements.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": peut_preparer,
            "peut_gerer_affectations": peut_gerer,
            "peut_gerer_clients": peut_gerer,
            "personnage_ba": personnage_ba,
            "annonces": _charger_annonces_publiees(db)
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
    code: str = "terres_neutres",
    trajet_id: int | None = None,
    mission_id: int | None = None
):
    cartes = db.scalars(
        select(Carte)
        .where(Carte.code.in_(CARTES_ADMINISTRABLES))
        .order_by(Carte.nom)
    ).all()
    if code not in CARTES_ADMINISTRABLES:
        code = "terres_neutres"

    if mission_id is not None and trajet_id is None:
        mission = db.get(Mission, mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission introuvable.")
        if mission.statut not in {"brouillon", "ouverte", "en_cours"}:
            raise HTTPException(
                status_code=409,
                detail="Cette mission ne peut plus recevoir de trajet."
            )
        if mission.trajet is not None:
            raise HTTPException(
                status_code=409,
                detail="Cette mission possède déjà un trajet."
            )
        mission_commandes = [
            {
                "id": commande.id,
                "reference": commande.reference_commande,
                "intitule": commande.intitule,
                "carte_id": commande.carte_id,
                "x": commande.coord_x,
                "y": commande.coord_y,
            }
            for commande in db.scalars(
                select(Commande)
                .where(Commande.mission_id == mission.id)
                .order_by(Commande.id)
            ).all()
        ]
    else:
        mission_commandes = []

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
            ),
            "trajet_id": trajet_id,
            "mission_id": mission_id,
            "mission_commandes": mission_commandes,
        }
    )

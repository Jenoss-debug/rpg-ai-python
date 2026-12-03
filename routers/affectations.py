from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.models import (
    Affectation,
    Coursier,
    Mission,
    Personnage,
    Utilisateur
)
from dependencies.auth import exiger_gestion_affectations
from routers.templates import templates


router = APIRouter()
STATUTS_AFFECTATION = {
    "en_cours": "En cours",
    "terminee": "Terminée",
    "revoquee": "Révoquée"
}


def charger_mission(db: Session, mission_id: int) -> Mission:
    mission = db.scalar(
        select(Mission)
        .options(
            selectinload(Mission.type_mission),
            selectinload(Mission.secteur),
            selectinload(Mission.carte),
            selectinload(Mission.grades_autorises)
        )
        .where(Mission.id == mission_id)
    )
    if mission is None:
        raise HTTPException(status_code=404, detail="Mission introuvable.")
    return mission


def charger_donnees_affectations(
    db: Session,
    mission: Mission
) -> tuple[list[Affectation], list[Coursier]]:
    affectations = db.scalars(
        select(Affectation)
        .options(
            selectinload(Affectation.coursier)
            .selectinload(Coursier.personnage)
            .selectinload(Personnage.compte),
            selectinload(Affectation.coursier).selectinload(Coursier.grade),
            selectinload(Affectation.personnage_historique)
            .selectinload(Personnage.compte)
        )
        .where(Affectation.mission_id == mission.id)
        .order_by(Affectation.created_at, Affectation.id)
    ).all()
    coursiers_affectes = {
        affectation.coursier_id
        for affectation in affectations
        if affectation.coursier_id is not None
    }
    personnages_historiques_affectes = {
        affectation.personnage_historique_id
        for affectation in affectations
        if affectation.personnage_historique_id is not None
    }
    grades_autorises = {grade.id for grade in mission.grades_autorises}
    if not grades_autorises:
        return affectations, []

    requete_coursiers = (
        select(Coursier)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .options(
            selectinload(Coursier.grade),
            selectinload(Coursier.personnage).selectinload(Personnage.compte)
        )
        .where(Coursier.grade_id.in_(grades_autorises))
        .order_by(Personnage.matricule, Personnage.id)
    )
    if coursiers_affectes:
        requete_coursiers = requete_coursiers.where(
            Coursier.id.not_in(coursiers_affectes)
        )
    if personnages_historiques_affectes:
        requete_coursiers = requete_coursiers.where(
            Coursier.personnage_id.not_in(personnages_historiques_affectes)
        )
    coursiers_disponibles = db.scalars(requete_coursiers).all()
    return affectations, coursiers_disponibles


def rendre_fiche_affectations(
    request: Request,
    utilisateur: Utilisateur,
    db: Session,
    mission: Mission,
    erreur: str | None = None,
    status_code: int = 200
):
    affectations, coursiers_disponibles = charger_donnees_affectations(
        db,
        mission
    )
    return templates.TemplateResponse(
        request=request,
        name="affectations_mission.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": False,
            "peut_gerer_affectations": True,
            "peut_gerer_clients": True,
            "mission": mission,
            "affectations": affectations,
            "coursiers_disponibles": coursiers_disponibles,
            "statuts_affectation": STATUTS_AFFECTATION,
            "erreur": erreur
        },
        status_code=status_code
    )


@router.get("/affectations")
def liste_missions_affectations(
    request: Request,
    utilisateur: Utilisateur = Depends(exiger_gestion_affectations),
    db: Session = Depends(get_db)
):
    missions = db.scalars(
        select(Mission)
        .options(selectinload(Mission.type_mission))
        .order_by(Mission.created_at.desc(), Mission.id.desc())
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="affectations_missions.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": False,
            "peut_gerer_affectations": True,
            "peut_gerer_clients": True,
            "missions": missions,
            "statuts_mission": {
                "brouillon": "Brouillon",
                "ouverte": "Ouverte",
                "en_cours": "En cours",
                "terminee": "Terminée",
                "annulee": "Annulée"
            }
        }
    )


@router.get("/affectations/missions/{mission_id}")
def fiche_mission_affectations(
    request: Request,
    mission_id: int,
    utilisateur: Utilisateur = Depends(exiger_gestion_affectations),
    db: Session = Depends(get_db)
):
    mission = charger_mission(db, mission_id)
    return rendre_fiche_affectations(request, utilisateur, db, mission)


@router.post("/affectations/missions/{mission_id}")
def creer_affectations(
    request: Request,
    mission_id: int,
    coursier_ids: list[int] = Form(...),
    utilisateur: Utilisateur = Depends(exiger_gestion_affectations),
    db: Session = Depends(get_db)
):
    mission = charger_mission(db, mission_id)
    if not coursier_ids:
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur="Sélectionnez au moins un coursier.",
            status_code=400
        )
    if len(coursier_ids) != len(set(coursier_ids)):
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur="Un coursier est présent plusieurs fois dans la sélection.",
            status_code=400
        )

    grades_autorises = {grade.id for grade in mission.grades_autorises}
    if not grades_autorises:
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur="Aucun grade n’est autorisé pour cette mission.",
            status_code=400
        )

    coursiers = db.scalars(
        select(Coursier)
        .options(selectinload(Coursier.grade), selectinload(Coursier.personnage))
        .where(Coursier.id.in_(coursier_ids))
    ).all()
    if len(coursiers) != len(coursier_ids):
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur="Un profil Coursier sélectionné est introuvable.",
            status_code=404
        )

    incompatibles = [
        coursier for coursier in coursiers
        if coursier.grade_id not in grades_autorises
    ]
    if incompatibles:
        matricules = ", ".join(
            coursier.personnage.matricule for coursier in incompatibles
        )
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur=f"Le grade du ou des coursiers suivants n’est pas autorisé : {matricules}.",
            status_code=400
        )

    personnages_coursiers = {coursier.personnage_id for coursier in coursiers}
    deja_affectes = set(db.scalars(
        select(Affectation.coursier_id).where(
            Affectation.mission_id == mission.id,
            Affectation.coursier_id.in_(coursier_ids)
        )
    ).all())
    personnages_deja_affectes = set(db.scalars(
        select(Affectation.personnage_historique_id).where(
            Affectation.mission_id == mission.id,
            Affectation.personnage_historique_id.in_(personnages_coursiers)
        )
    ).all())
    if personnages_deja_affectes:
        deja_affectes.update(
            coursier.id
            for coursier in coursiers
            if coursier.personnage_id in personnages_deja_affectes
        )
    if deja_affectes:
        matricules = ", ".join(
            coursier.personnage.matricule
            for coursier in coursiers
            if coursier.id in deja_affectes
        )
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur=f"Une affectation existe déjà pour : {matricules}.",
            status_code=409
        )

    db.add_all([
        Affectation(
            mission_id=mission.id,
            coursier_id=coursier.id,
            statut="en_cours"
        )
        for coursier in coursiers
    ])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        mission = charger_mission(db, mission_id)
        conflits = set(db.scalars(
            select(Affectation.coursier_id).where(
                Affectation.mission_id == mission.id,
                Affectation.coursier_id.in_(coursier_ids)
            )
        ).all())
        personnages_conflits = set(db.scalars(
            select(Affectation.personnage_historique_id).where(
                Affectation.mission_id == mission.id,
                Affectation.personnage_historique_id.in_(personnages_coursiers)
            )
        ).all())
        if personnages_conflits:
            conflits.update(
                coursier.id
                for coursier in coursiers
                if coursier.personnage_id in personnages_conflits
            )
        if not conflits:
            raise
        matricules = ", ".join(
            coursier.personnage.matricule
            for coursier in coursiers
            if coursier.id in conflits
        )
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur=f"Une affectation vient d’être créée en parallèle pour : {matricules}.",
            status_code=409
        )

    return RedirectResponse(
        url=f"/affectations/missions/{mission.id}",
        status_code=303
    )


@router.post("/affectations/{affectation_id}/statut")
def modifier_statut_affectation(
    affectation_id: int,
    statut: str = Form(...),
    utilisateur: Utilisateur = Depends(exiger_gestion_affectations),
    db: Session = Depends(get_db)
):
    affectation = db.get(Affectation, affectation_id)
    if affectation is None:
        raise HTTPException(
            status_code=404,
            detail="Affectation introuvable."
        )
    if statut not in STATUTS_AFFECTATION:
        raise HTTPException(
            status_code=422,
            detail="Statut d’affectation non autorisé."
        )

    affectation.statut = statut
    db.commit()
    destination = (
        f"/admin/missions/{affectation.mission_id}"
        if utilisateur.role == "admin"
        else f"/affectations/missions/{affectation.mission_id}"
    )
    return RedirectResponse(url=destination, status_code=303)

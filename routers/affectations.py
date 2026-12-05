from datetime import date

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
            selectinload(Affectation.coursier)
            .selectinload(Coursier.personnage)
            .selectinload(Personnage.carte),
            selectinload(Affectation.coursier).selectinload(Coursier.grade),
            selectinload(Affectation.personnage_historique)
            .selectinload(Personnage.compte),
            selectinload(Affectation.personnage_historique)
            .selectinload(Personnage.carte)
        )
        .where(Affectation.mission_id == mission.id)
        .order_by(
            Affectation.date_affectation,
            Affectation.created_at,
            Affectation.id
        )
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
    coursier_ids: list[int] = Form(default=[]),
    utilisateur: Utilisateur = Depends(exiger_gestion_affectations),
    db: Session = Depends(get_db)
):
    mission = charger_mission(db, mission_id)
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
    if coursier_ids and not grades_autorises:
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur="Aucun grade n’est autorisé pour cette mission.",
            status_code=400
        )

    coursiers = (
        db.scalars(
            select(Coursier)
            .options(
                selectinload(Coursier.grade),
                selectinload(Coursier.personnage)
            )
            .where(Coursier.id.in_(coursier_ids))
        ).all()
        if coursier_ids
        else []
    )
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

    affectations_existantes = db.scalars(
        select(Affectation).where(
            Affectation.mission_id == mission.id,
            Affectation.coursier_id.is_not(None)
        )
    ).all()
    ids_affectes = {
        affectation.coursier_id for affectation in affectations_existantes
    }
    personnages_coursiers = {coursier.personnage_id for coursier in coursiers}
    personnages_historiques = (
        set(
            db.scalars(
                select(Affectation.personnage_historique_id).where(
                    Affectation.mission_id == mission.id,
                    Affectation.personnage_historique_id.in_(
                        personnages_coursiers
                    )
                )
            ).all()
        )
        if personnages_coursiers
        else set()
    )
    conflits_historiques = [
        coursier for coursier in coursiers
        if coursier.personnage_id in personnages_historiques
    ]
    if conflits_historiques:
        matricules = ", ".join(
            coursier.personnage.matricule for coursier in conflits_historiques
        )
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur=f"Une affectation historique existe déjà pour : {matricules}.",
            status_code=409
        )
    ids_selectionnes = set(coursier_ids)
    nouveaux_ids = ids_selectionnes - ids_affectes
    for affectation in affectations_existantes:
        if affectation.coursier_id not in ids_selectionnes:
            db.delete(affectation)
    db.add_all(
        [
            Affectation(
                mission_id=mission.id,
                coursier_id=coursier.id,
                statut="en_cours",
                date_affectation=date.today()
            )
            for coursier in coursiers
            if coursier.id in nouveaux_ids
        ]
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        conflits = set(
            db.scalars(
                select(Affectation.coursier_id).where(
                    Affectation.mission_id == mission.id,
                    Affectation.coursier_id.in_(nouveaux_ids)
                )
            ).all()
        ) if nouveaux_ids else set()
        personnages_nouveaux = {
            coursier.personnage_id
            for coursier in coursiers
            if coursier.id in nouveaux_ids
        }
        personnages_conflits = (
            set(
                db.scalars(
                    select(Affectation.personnage_historique_id).where(
                        Affectation.mission_id == mission.id,
                        Affectation.personnage_historique_id.in_(
                            personnages_nouveaux
                        )
                    )
                ).all()
            )
            if personnages_nouveaux
            else set()
        )
        if personnages_conflits:
            conflits.update(
                coursier.id
                for coursier in coursiers
                if coursier.id in nouveaux_ids
                and coursier.personnage_id in personnages_conflits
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
            erreur=(
                "Une affectation vient d’être créée en parallèle pour : "
                f"{matricules}."
            ),
            status_code=409
        )

    return RedirectResponse(
        url=(
            f"/admin/missions/{mission.id}"
            if utilisateur.role == "admin"
            else f"/affectations/missions/{mission.id}"
        ),
        status_code=303
    )


@router.post("/affectations/missions/{mission_id}/dates")
async def modifier_dates_affectations(
    request: Request,
    mission_id: int,
    utilisateur: Utilisateur = Depends(exiger_gestion_affectations),
    db: Session = Depends(get_db)
):
    mission = charger_mission(db, mission_id)
    form = await request.form()
    valeurs_dates = {
        key[len("date_affectation_"):]: value
        for key, value in form.multi_items()
        if key.startswith("date_affectation_")
    }
    try:
        dates = {
            int(identifiant): date.fromisoformat(str(valeur))
            for identifiant, valeur in valeurs_dates.items()
        }
    except (TypeError, ValueError):
        return rendre_fiche_affectations(
            request,
            utilisateur,
            db,
            mission,
            erreur="Une date d’affectation est invalide.",
            status_code=400
        )

    if dates:
        affectations = db.scalars(
            select(Affectation).where(
                Affectation.mission_id == mission.id,
                Affectation.id.in_(dates)
            )
        ).all()
        if len(affectations) != len(dates):
            raise HTTPException(
                status_code=404,
                detail="Une affectation sélectionnée est introuvable."
            )
        for affectation in affectations:
            affectation.date_affectation = dates[affectation.id]
    db.commit()
    destination = (
        f"/admin/missions/{mission.id}"
        if utilisateur.role == "admin"
        else f"/affectations/missions/{mission.id}"
    )
    return RedirectResponse(url=destination, status_code=303)

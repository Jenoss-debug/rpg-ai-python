from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.models import (
    Carte,
    Client,
    Commande,
    Coursier,
    Grade,
    Mission,
    Personnage,
    Secteur,
    Trajet,
    TypeMission,
    Utilisateur
)
from dependencies.auth import exiger_admin
from routers.clients import resoudre_client
from routers.affectations import (
    charger_donnees_affectations
)
from routers.trajets import MISSIONS_RECEVABLES, statut_trajet
from routers.templates import templates


router = APIRouter()
STATUTS_MISSION = {
    "brouillon": "Brouillon",
    "ouverte": "Ouverte",
    "en_cours": "En cours",
    "terminee": "Terminée",
    "annulee": "Annulée"
}
STATUTS_MISSION_TERMINEES = ("terminee", "annulee")
NOMBRE_MISSIONS_PAR_PAGE = 8
TYPES_MISSION_SANS_CLIENT_COORDONNEES = frozenset({
    "livraison",
    "gestion_secteur",
    "recrutement"
})


def _obtenir_mission(db: Session, mission_id: int) -> Mission:
    mission = db.scalar(
        select(Mission)
        .options(
            selectinload(Mission.type_mission),
            selectinload(Mission.secteur),
            selectinload(Mission.carte),
            selectinload(Mission.grades_autorises),
            selectinload(Mission.client).selectinload(Client.personnage),
            selectinload(Mission.createur)
        )
        .where(Mission.id == mission_id)
    )
    if mission is None:
        raise HTTPException(status_code=404, detail="Mission introuvable.")
    return mission


def _parser_identifiant_optionnel(
    valeur: str,
    libelle: str
) -> tuple[int | None, str | None]:
    valeur = valeur.strip()
    if not valeur:
        return None, None
    try:
        return int(valeur), None
    except ValueError:
        return None, f"Le choix « {libelle} » est invalide."


def _valider_coordonnees(
    db: Session,
    carte_id: int,
    valeurs: tuple[str | None, str | None, str | None, str | None],
    valeurs_existantes: tuple[
        int | None, int | None, int | None, int | None
    ] = (None, None, None, None)
) -> tuple[
    Carte | None,
    tuple[int | None, int | None, int | None, int | None],
    str | None
]:
    carte = db.get(Carte, carte_id)
    if carte is None:
        return None, valeurs_existantes, "La carte sélectionnée est introuvable."

    coordonnees: list[int | None] = []
    for valeur, existante, axe, libelle in zip(
        valeurs,
        valeurs_existantes,
        ("x", "y", "x", "y"),
        ("départ X", "départ Y", "arrivée X", "arrivée Y")
    ):
        if valeur is None:
            coordonnee = existante
        elif not valeur.strip():
            coordonnee = None
        else:
            try:
                coordonnee = int(valeur)
            except ValueError:
                return carte, valeurs_existantes, f"La coordonnée {libelle} doit être un entier."
        if coordonnee is not None:
            limite = carte.largeur if axe == "x" else carte.hauteur
            if not 0 <= coordonnee < limite:
                return (
                    carte,
                    valeurs_existantes,
                    f"La coordonnée {libelle} doit être comprise entre 0 et {limite - 1}."
                )
        coordonnees.append(coordonnee)

    return carte, (
        coordonnees[0],
        coordonnees[1],
        coordonnees[2],
        coordonnees[3]
    ), None


def _charger_references(
    db: Session,
    type_mission_id: int,
    secteur_id: str,
    grade_ids: list[int]
) -> tuple[TypeMission | None, Secteur | None, list[Grade], str | None]:
    type_mission = db.get(TypeMission, type_mission_id)
    if type_mission is None:
        return None, None, [], "Le type de mission est introuvable."

    secteur_identifiant, erreur = _parser_identifiant_optionnel(
        secteur_id,
        "secteur"
    )
    if erreur:
        return None, None, [], erreur
    secteur = (
        db.get(Secteur, secteur_identifiant)
        if secteur_identifiant is not None
        else None
    )
    if secteur_identifiant is not None and secteur is None:
        return None, None, [], "Le secteur sélectionné est introuvable."

    grade_ids_uniques = set(grade_ids)
    grades = (
        db.scalars(
            select(Grade)
            .where(Grade.id.in_(grade_ids_uniques))
            .order_by(Grade.rang)
        ).all()
        if grade_ids_uniques
        else []
    )
    if len(grades) != len(grade_ids_uniques):
        return None, None, [], "Un grade sélectionné est introuvable."

    return type_mission, secteur, grades, None


def _rendre_formulaire_mission(
    request: Request,
    administrateur: Utilisateur,
    db: Session,
    mode: str,
    titre: str = "",
    description: str = "",
    description_publique: str = "",
    publique: bool = False,
    type_mission_id: int | None = None,
    secteur_id: str = "",
    carte_id: int | None = None,
    depart_x: str | int | None = None,
    depart_y: str | int | None = None,
    arrivee_x: str | int | None = None,
    arrivee_y: str | int | None = None,
    estimation_gain: str = "",
    gains: str = "",
    recompense_po: str = "",
    statut: str = "brouillon",
    grade_ids: list[int] | None = None,
    client_lookup: str = "",
    nouveau_client_matricule: str = "",
    nouveau_client_nom: str = "",
    client_description: str = "",
    creer_client_pour_personnage: bool = False,
    mission_id: int | None = None,
    erreur: str | None = None,
    status_code: int = 200
):
    if carte_id is None:
        carte_par_defaut = db.scalar(
            select(Carte).where(Carte.code == "terres_neutres")
        )
        if carte_par_defaut is None:
            raise HTTPException(
                status_code=500,
                detail="La carte Terres neutres est absente."
            )
        carte_id = carte_par_defaut.id

    type_mission_selectionne = (
        db.get(TypeMission, type_mission_id)
        if type_mission_id is not None
        else None
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_mission_form.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "mode": mode,
            "titre": titre,
            "description": description,
            "description_publique": description_publique,
            "publique": publique,
            "type_mission_id": type_mission_id,
            "type_mission_code": (
                type_mission_selectionne.code
                if type_mission_selectionne is not None
                else None
            ),
            "secteur_id": secteur_id,
            "carte_id": carte_id,
            "depart_x": depart_x,
            "depart_y": depart_y,
            "arrivee_x": arrivee_x,
            "arrivee_y": arrivee_y,
            "estimation_gain": estimation_gain,
            "gains": gains,
            "recompense_po": recompense_po,
            "statut": statut,
            "grade_ids": grade_ids or [],
            "client_lookup": client_lookup,
            "nouveau_client_matricule": nouveau_client_matricule,
            "nouveau_client_nom": nouveau_client_nom,
            "client_description": client_description,
            "creer_client_pour_personnage": creer_client_pour_personnage,
            "personnages_client": db.scalars(
                select(Personnage)
                .options(selectinload(Personnage.client))
                .order_by(Personnage.matricule)
            ).all(),
            "mission_id": mission_id,
            "erreur": erreur,
            "types_missions": db.scalars(
                select(TypeMission).order_by(TypeMission.nom)
            ).all(),
            "secteurs": db.scalars(
                select(Secteur).order_by(Secteur.nom)
            ).all(),
            "cartes": db.scalars(select(Carte).order_by(Carte.nom)).all(),
            "grades": db.scalars(
                select(Grade).order_by(Grade.rang)
            ).all(),
            "libelles_statuts": STATUTS_MISSION
        },
        status_code=status_code
    )


def _valider_champs(
    titre: str,
    description: str,
    estimation_gain: str,
    gains: str,
    recompense_po: str,
    statut: str
) -> tuple[str, str, int | None, int | None, int | None, str | None]:
    titre = titre.strip()
    description = description.strip()
    if not titre:
        return titre, description, None, None, None, "Le titre est obligatoire."
    if len(titre) > 150:
        return titre, description, None, None, None, "Le titre ne peut pas dépasser 150 caractères."
    if not description:
        return titre, description, None, None, None, "La description est obligatoire."
    if statut not in STATUTS_MISSION:
        return titre, description, None, None, None, "Le statut sélectionné est invalide."

    valeur_recompense = recompense_po.strip()
    if not valeur_recompense:
        recompense = None
    else:
        try:
            recompense = int(valeur_recompense)
        except ValueError:
            return titre, description, None, None, None, "La récompense doit être un nombre entier."
        if recompense < 0:
            return titre, description, None, None, None, "La récompense ne peut pas être négative."

    valeur_estimation = estimation_gain.strip()
    if not valeur_estimation:
        estimation = None
    else:
        try:
            estimation = int(valeur_estimation)
        except ValueError:
            return titre, description, recompense, None, None, "L’estimation du gain doit être un nombre entier."

    valeur_gains = gains.strip()
    if not valeur_gains:
        gain = None
    else:
        try:
            gain = int(valeur_gains)
        except ValueError:
            return titre, description, recompense, estimation, None, "Le gain doit être un nombre entier."

    return titre, description, recompense, estimation, gain, None


def _charger_page_missions(
    db: Session,
    conditions: list,
    statuts: tuple[str, ...],
    page: int
) -> tuple[list[Mission], int, int]:
    conditions_liste = [*conditions, Mission.statut.in_(statuts)]
    total = db.scalar(
        select(func.count(Mission.id)).where(*conditions_liste)
    ) or 0
    nombre_pages = max(
        1,
        (total + NOMBRE_MISSIONS_PAR_PAGE - 1) // NOMBRE_MISSIONS_PAR_PAGE
    )
    page = min(page, nombre_pages)
    missions = db.scalars(
        select(Mission)
        .options(
            selectinload(Mission.type_mission),
            selectinload(Mission.secteur),
            selectinload(Mission.carte)
        )
        .where(*conditions_liste)
        .order_by(Mission.created_at.desc(), Mission.id.desc())
        .offset((page - 1) * NOMBRE_MISSIONS_PAR_PAGE)
        .limit(NOMBRE_MISSIONS_PAR_PAGE)
    ).all()
    return missions, total, page


def _url_page_missions(
    page_traitement: int,
    page_terminees: int,
    filtres: dict[str, str]
) -> str:
    return "/admin/missions?" + urlencode({
        **filtres,
        "page_traitement": page_traitement,
        "page_terminees": page_terminees
    })


def _contexte_pagination_missions(
    total: int,
    page: int,
    page_traitement: int,
    page_terminees: int,
    filtres: dict[str, str],
    nom_page: str
) -> dict:
    nombre_pages = max(
        1,
        (total + NOMBRE_MISSIONS_PAR_PAGE - 1) // NOMBRE_MISSIONS_PAR_PAGE
    )
    return {
        "page": page,
        "nombre_pages": nombre_pages,
        "total": total,
        "precedent": (
            _url_page_missions(
                page - 1 if nom_page == "page_traitement" else page_traitement,
                page_terminees if nom_page == "page_traitement" else page - 1,
                filtres
            )
            if page > 1 else None
        ),
        "suivant": (
            _url_page_missions(
                page + 1 if nom_page == "page_traitement" else page_traitement,
                page_terminees if nom_page == "page_traitement" else page + 1,
                filtres
            )
            if page < nombre_pages else None
        )
    }


@router.get("/admin/missions")
def liste_missions(
    request: Request,
    type_mission: str = "",
    statut: str = "",
    visibilite: str = "",
    page_traitement: int = 1,
    page_terminees: int = 1,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    conditions = []
    if type_mission:
        conditions.append(Mission.type_mission.has(TypeMission.code == type_mission))
    if statut:
        conditions.append(Mission.statut == statut)
    if visibilite == "publique":
        conditions.append(Mission.publique.is_(True))
    elif visibilite == "privee":
        conditions.append(Mission.publique.is_(False))

    page_traitement = max(1, page_traitement)
    page_terminees = max(1, page_terminees)
    filtres = {
        nom: valeur
        for nom, valeur in (
            ("type_mission", type_mission),
            ("statut", statut),
            ("visibilite", visibilite)
        )
        if valeur
    }
    missions_a_traiter, total_a_traiter, page_traitement = (
        _charger_page_missions(
            db,
            conditions,
            tuple(
                statut_code
                for statut_code in STATUTS_MISSION
                if statut_code not in STATUTS_MISSION_TERMINEES
            ),
            page_traitement
        )
    )
    missions_terminees, total_terminees, page_terminees = (
        _charger_page_missions(
            db,
            conditions,
            STATUTS_MISSION_TERMINEES,
            page_terminees
        )
    )
    totaux = db.execute(
        select(
            func.coalesce(func.sum(Mission.estimation_gain), 0),
            func.coalesce(func.sum(Mission.gains), 0)
        ).where(*conditions)
    ).one()
    return templates.TemplateResponse(
        request=request,
        name="admin_missions.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "missions_a_traiter": missions_a_traiter,
            "missions_terminees": missions_terminees,
            "total_estimations": totaux[0],
            "total_gains": totaux[1],
            "pagination_a_traiter": _contexte_pagination_missions(
                total_a_traiter,
                page_traitement,
                page_traitement,
                page_terminees,
                filtres,
                "page_traitement"
            ),
            "pagination_terminees": _contexte_pagination_missions(
                total_terminees,
                page_terminees,
                page_traitement,
                page_terminees,
                filtres,
                "page_terminees"
            ),
            "filtres": {
                "type_mission": type_mission,
                "statut": statut,
                "visibilite": visibilite
            },
            "types_missions": db.scalars(
                select(TypeMission).order_by(TypeMission.nom)
            ).all(),
            "libelles_statuts": STATUTS_MISSION
        }
    )


@router.get("/admin/missions/nouveau")
def formulaire_nouvelle_mission(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    return _rendre_formulaire_mission(
        request,
        administrateur,
        db,
        mode="creation"
    )


@router.post("/admin/missions")
def creer_mission(
    request: Request,
    titre: str = Form(...),
    description: str = Form(...),
    type_mission_id: int = Form(...),
    statut: str = Form("brouillon"),
    description_publique: str = Form(""),
    publique: bool = Form(False),
    secteur_id: str = Form(""),
    carte_id: int = Form(...),
    depart_x: str | None = Form(None),
    depart_y: str | None = Form(None),
    arrivee_x: str | None = Form(None),
    arrivee_y: str | None = Form(None),
    estimation_gain: str = Form(""),
    gains: str = Form(""),
    recompense_po: str = Form(""),
    grade_ids: list[int] = Form([]),
    client_lookup: str = Form(""),
    nouveau_client_matricule: str = Form(""),
    nouveau_client_nom: str = Form(""),
    client_description: str = Form(""),
    creer_client_pour_personnage: bool = Form(False),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    titre, description, recompense, estimation, gain, erreur = _valider_champs(
        titre, description, estimation_gain, gains, recompense_po, statut
    )
    type_mission, secteur, grades, erreur_refs = _charger_references(
        db, type_mission_id, secteur_id, grade_ids
    )
    if (
        type_mission is not None
        and type_mission.code in TYPES_MISSION_SANS_CLIENT_COORDONNEES
    ):
        carte = db.get(Carte, carte_id)
        coordonnees = (None, None, None, None)
        erreur_coordonnees = (
            None if carte is not None else "La carte sélectionnée est introuvable."
        )
        client, erreur_client = None, None
    else:
        carte, coordonnees, erreur_coordonnees = _valider_coordonnees(
            db,
            carte_id,
            (depart_x, depart_y, arrivee_x, arrivee_y)
        )
        client, erreur_client = resoudre_client(
            db,
            client_lookup,
            nouveau_client_matricule,
            nouveau_client_nom,
            client_description,
            creer_client_pour_personnage,
            administrateur.id
        )
    if erreur is None:
        erreur = erreur_refs or erreur_coordonnees or erreur_client

    if erreur:
        return _rendre_formulaire_mission(
            request,
            administrateur,
            db,
            mode="creation",
            titre=titre,
            description=description,
            description_publique=description_publique,
            publique=publique,
            type_mission_id=type_mission_id,
            secteur_id=secteur_id,
            carte_id=carte_id,
            depart_x=depart_x,
            depart_y=depart_y,
            arrivee_x=arrivee_x,
            arrivee_y=arrivee_y,
            estimation_gain=estimation_gain,
            gains=gains,
            recompense_po=recompense_po,
            statut=statut,
            grade_ids=grade_ids,
            client_lookup=client_lookup,
            nouveau_client_matricule=nouveau_client_matricule,
            nouveau_client_nom=nouveau_client_nom,
            client_description=client_description,
            creer_client_pour_personnage=creer_client_pour_personnage,
            erreur=erreur,
            status_code=400
        )

    mission = Mission(
        titre=titre,
        description=description,
        description_publique=description_publique.strip() or None,
        publique=publique,
        type_mission=type_mission,
        secteur=secteur,
        carte=carte,
        depart_x=coordonnees[0],
        depart_y=coordonnees[1],
        arrivee_x=coordonnees[2],
        arrivee_y=coordonnees[3],
        estimation_gain=estimation,
        gains=gain,
        recompense_po=recompense,
        statut=statut,
        client=client,
        cree_par_utilisateur_id=administrateur.id,
        grades_autorises=grades
    )
    db.add(mission)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _rendre_formulaire_mission(
            request,
            administrateur,
            db,
            mode="creation",
            titre=titre,
            description=description,
            description_publique=description_publique,
            publique=publique,
            type_mission_id=type_mission_id,
            secteur_id=secteur_id,
            carte_id=carte_id,
            depart_x=depart_x,
            depart_y=depart_y,
            arrivee_x=arrivee_x,
            arrivee_y=arrivee_y,
            estimation_gain=estimation_gain,
            gains=gains,
            recompense_po=recompense_po,
            statut=statut,
            grade_ids=grade_ids,
            client_lookup=client_lookup,
            nouveau_client_matricule=nouveau_client_matricule,
            nouveau_client_nom=nouveau_client_nom,
            client_description=client_description,
            creer_client_pour_personnage=creer_client_pour_personnage,
            erreur="Une référence sélectionnée n’est plus valide.",
            status_code=409
        )

    return RedirectResponse(
        url=f"/admin/missions/{mission.id}",
        status_code=303
    )


@router.get("/admin/missions/{mission_id}")
def fiche_mission(
    request: Request,
    mission_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    mission = _obtenir_mission(db, mission_id)
    trajet_associe = db.scalar(
        select(Trajet)
        .options(selectinload(Trajet.etapes))
        .where(Trajet.mission_id == mission.id)
    )
    trajets_brouillons = (
        db.scalars(
            select(Trajet)
            .options(selectinload(Trajet.etapes))
            .where(Trajet.mission_id.is_(None))
            .order_by(Trajet.updated_at.desc(), Trajet.id.desc())
        ).all()
        if trajet_associe is None and mission.statut in MISSIONS_RECEVABLES
        else []
    )
    affectations, coursiers_disponibles = charger_donnees_affectations(
        db,
        mission
    )
    commandes = (
        db.scalars(
            select(Commande)
            .options(
                selectinload(Commande.client).selectinload(Client.personnage),
                selectinload(Commande.coursier)
                .selectinload(Coursier.personnage)
            )
            .where(Commande.mission_id == mission.id)
            .order_by(Commande.date_demande.desc(), Commande.id.desc())
        ).all()
        if mission.type_mission.code == "livraison"
        else []
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_mission_detail.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "mission": mission,
            "trajet_associe": trajet_associe,
            "trajets_brouillons": trajets_brouillons,
            "peut_associer_trajet": mission.statut in MISSIONS_RECEVABLES,
            "statut_trajet": statut_trajet,
            "affectations": affectations,
            "coursiers_disponibles": coursiers_disponibles,
            "commandes": commandes,
            "peut_gerer_affectations": True,
            "libelle_statut": STATUTS_MISSION[mission.statut],
            "grades_autorises": sorted(
                mission.grades_autorises,
                key=lambda grade: grade.rang
            )
        }
    )


@router.post("/admin/missions/{mission_id}/terminer")
def terminer_mission(
    mission_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    mission = _obtenir_mission(db, mission_id)
    if mission.statut not in {"ouverte", "en_cours"}:
        raise HTTPException(
            status_code=409,
            detail="Seule une mission ouverte ou en cours peut être terminée."
        )

    date_cloture = datetime.now(timezone.utc)
    mission.statut = "terminee"
    mission.gains = mission.estimation_gain
    commandes = db.scalars(
        select(Commande).where(Commande.mission_id == mission.id)
    ).all()
    for commande in commandes:
        commande.statut = "terminee"
        commande.date_cloture = date_cloture

    db.commit()
    return RedirectResponse(
        url=f"/admin/missions/{mission.id}",
        status_code=303
    )


@router.get("/admin/missions/{mission_id}/modifier")
def formulaire_modifier_mission(
    request: Request,
    mission_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    mission = _obtenir_mission(db, mission_id)
    return _rendre_formulaire_mission(
        request,
        administrateur,
        db,
        mode="modification",
        titre=mission.titre,
        description=mission.description,
        description_publique=mission.description_publique or "",
        publique=mission.publique,
        type_mission_id=mission.type_mission_id,
        secteur_id=str(mission.secteur_id or ""),
        carte_id=mission.carte_id,
        depart_x=mission.depart_x,
        depart_y=mission.depart_y,
        arrivee_x=mission.arrivee_x,
        arrivee_y=mission.arrivee_y,
        estimation_gain=(
            str(mission.estimation_gain)
            if mission.estimation_gain is not None
            else ""
        ),
        gains=(
            str(mission.gains)
            if mission.gains is not None
            else ""
        ),
        client_lookup=(
            mission.client.personnage.matricule
            if mission.client is not None
            else ""
        ),
        recompense_po=(
            str(mission.recompense_po)
            if mission.recompense_po is not None
            else ""
        ),
        statut=mission.statut,
        grade_ids=[grade.id for grade in mission.grades_autorises],
        mission_id=mission.id
    )


@router.post("/admin/missions/{mission_id}/modifier")
def modifier_mission(
    request: Request,
    mission_id: int,
    titre: str = Form(...),
    description: str = Form(...),
    type_mission_id: int = Form(...),
    statut: str = Form("brouillon"),
    description_publique: str = Form(""),
    publique: bool = Form(False),
    secteur_id: str = Form(""),
    carte_id: int = Form(...),
    depart_x: str | None = Form(None),
    depart_y: str | None = Form(None),
    arrivee_x: str | None = Form(None),
    arrivee_y: str | None = Form(None),
    estimation_gain: str = Form(""),
    gains: str = Form(""),
    recompense_po: str = Form(""),
    grade_ids: list[int] = Form([]),
    client_lookup: str = Form(""),
    nouveau_client_matricule: str = Form(""),
    nouveau_client_nom: str = Form(""),
    client_description: str = Form(""),
    creer_client_pour_personnage: bool = Form(False),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    mission = _obtenir_mission(db, mission_id)
    titre, description, recompense, estimation, gain, erreur = _valider_champs(
        titre, description, estimation_gain, gains, recompense_po, statut
    )
    type_mission, secteur, grades, erreur_refs = _charger_references(
        db, type_mission_id, secteur_id, grade_ids
    )
    if (
        type_mission is not None
        and type_mission.code in TYPES_MISSION_SANS_CLIENT_COORDONNEES
    ):
        carte = db.get(Carte, carte_id)
        coordonnees = (None, None, None, None)
        erreur_coordonnees = (
            None if carte is not None else "La carte sélectionnée est introuvable."
        )
        client, erreur_client = None, None
    else:
        carte, coordonnees, erreur_coordonnees = _valider_coordonnees(
            db,
            carte_id,
            (depart_x, depart_y, arrivee_x, arrivee_y),
            (
                mission.depart_x,
                mission.depart_y,
                mission.arrivee_x,
                mission.arrivee_y
            )
        )
        client, erreur_client = resoudre_client(
            db,
            client_lookup,
            nouveau_client_matricule,
            nouveau_client_nom,
            client_description,
            creer_client_pour_personnage,
            administrateur.id
        )
    if erreur is None:
        erreur = erreur_refs or erreur_coordonnees or erreur_client

    if erreur:
        return _rendre_formulaire_mission(
            request,
            administrateur,
            db,
            mode="modification",
            titre=titre,
            description=description,
            description_publique=description_publique,
            publique=publique,
            type_mission_id=type_mission_id,
            secteur_id=secteur_id,
            carte_id=carte_id,
            depart_x=depart_x,
            depart_y=depart_y,
            arrivee_x=arrivee_x,
            arrivee_y=arrivee_y,
            estimation_gain=estimation_gain,
            gains=gains,
            recompense_po=recompense_po,
            statut=statut,
            grade_ids=grade_ids,
            client_lookup=client_lookup,
            nouveau_client_matricule=nouveau_client_matricule,
            nouveau_client_nom=nouveau_client_nom,
            client_description=client_description,
            creer_client_pour_personnage=creer_client_pour_personnage,
            mission_id=mission.id,
            erreur=erreur,
            status_code=400
        )

    mission_id = mission.id
    mission.titre = titre
    mission.description = description
    mission.description_publique = description_publique.strip() or None
    mission.publique = publique
    mission.type_mission = type_mission
    mission.secteur = secteur
    mission.carte = carte
    mission.depart_x = coordonnees[0]
    mission.depart_y = coordonnees[1]
    mission.arrivee_x = coordonnees[2]
    mission.arrivee_y = coordonnees[3]
    mission.estimation_gain = estimation
    mission.gains = gain
    mission.recompense_po = recompense
    mission.statut = statut
    mission.client = client
    mission.grades_autorises = grades
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _rendre_formulaire_mission(
            request,
            administrateur,
            db,
            mode="modification",
            titre=titre,
            description=description,
            description_publique=description_publique,
            publique=publique,
            type_mission_id=type_mission_id,
            secteur_id=secteur_id,
            carte_id=carte_id,
            depart_x=depart_x,
            depart_y=depart_y,
            arrivee_x=arrivee_x,
            arrivee_y=arrivee_y,
            estimation_gain=estimation_gain,
            gains=gains,
            recompense_po=recompense_po,
            statut=statut,
            grade_ids=grade_ids,
            client_lookup=client_lookup,
            nouveau_client_matricule=nouveau_client_matricule,
            nouveau_client_nom=nouveau_client_nom,
            client_description=client_description,
            creer_client_pour_personnage=creer_client_pour_personnage,
            mission_id=mission_id,
            erreur="Une référence sélectionnée n’est plus valide.",
            status_code=409
        )

    return RedirectResponse(
        url=f"/admin/missions/{mission_id}",
        status_code=303
    )

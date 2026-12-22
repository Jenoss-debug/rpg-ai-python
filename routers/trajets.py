from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.models import (
    Carte,
    Commande,
    EtapeTrajet,
    Mission,
    Trajet,
)
from dependencies.auth import exiger_acces_preparation_itineraires
from routers.templates import templates


router = APIRouter()
STATUTS_MISSION_TERMINEES = frozenset({"terminee", "annulee"})
STATUTS_MISSION_ACTIVES = frozenset({"brouillon", "ouverte", "en_cours"})
MISSIONS_RECEVABLES = STATUTS_MISSION_ACTIVES


def statut_trajet(trajet: Trajet) -> str:
    if trajet.mission is None:
        return "brouillon"
    if trajet.mission.statut in STATUTS_MISSION_TERMINEES:
        return "archive"
    if trajet.mission.statut in STATUTS_MISSION_ACTIVES:
        return "actif"
    return "archive"


def _charger_trajet(db: Session, trajet_id: int) -> Trajet:
    trajet = db.scalar(
        select(Trajet)
        .options(
            selectinload(Trajet.mission).selectinload(Mission.commandes),
            selectinload(Trajet.etapes).selectinload(EtapeTrajet.commandes),
            selectinload(Trajet.etapes).selectinload(EtapeTrajet.carte),
        )
        .where(Trajet.id == trajet_id)
    )
    if trajet is None:
        raise HTTPException(status_code=404, detail="Trajet introuvable.")
    return trajet


def _associer_commandes(db: Session, trajet: Trajet, etape: EtapeTrajet) -> None:
    if trajet.mission is None:
        return
    commandes = db.scalars(
        select(Commande).where(Commande.mission_id == trajet.mission_id)
    ).all()
    etape.commandes = list(commandes)


def _definir_commandes_etape(
    db: Session,
    trajet: Trajet,
    etape: EtapeTrajet,
    commande_ids: object,
) -> None:
    if not isinstance(commande_ids, list):
        raise HTTPException(status_code=422, detail="Liste de commandes invalide.")
    if trajet.mission_id is None:
        etape.commandes = []
        return
    try:
        ids = {int(commande_id) for commande_id in commande_ids}
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Identifiant de commande invalide.") from None

    if not ids:
        etape.commandes = []
        return
    commandes = db.scalars(
        select(Commande).where(
            Commande.id.in_(ids),
            Commande.mission_id == trajet.mission_id,
        )
    ).all()
    if {commande.id for commande in commandes} != ids:
        raise HTTPException(
            status_code=422,
            detail="Une commande sélectionnée n’appartient pas à la mission du trajet."
        )
    etape.commandes = list(commandes)


def _normaliser_commentaire_etape(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise HTTPException(status_code=422, detail="Commentaire d’étape invalide.")
    if len(value) > 300:
        raise HTTPException(
            status_code=422,
            detail="Le commentaire d’une étape ne peut pas dépasser 300 caractères."
        )
    return value.strip() or None


@router.get("/trajets")
def liste_trajets(
    request: Request,
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
    page_a_traiter: int = 1,
    page_archives: int = 1,
):
    trajets = db.scalars(
        select(Trajet)
        .options(
            selectinload(Trajet.mission).selectinload(Mission.commandes),
            selectinload(Trajet.etapes),
        )
        .order_by(Trajet.updated_at.desc(), Trajet.id.desc())
    ).all()

    to_process = [trajet for trajet in trajets if statut_trajet(trajet) in {"brouillon", "actif"}]
    archives = [trajet for trajet in trajets if statut_trajet(trajet) == "archive"]

    def paginate(items: list[Trajet], page: int) -> tuple[list[Trajet], int, int]:
        page = max(1, page)
        total = len(items)
        pages = max(1, (total + 7) // 8)
        page = min(page, pages)
        start = (page - 1) * 8
        return items[start:start + 8], total, pages

    to_process, total_to_process, pages_to_process = paginate(to_process, page_a_traiter)
    archives, total_archives, pages_archives = paginate(archives, page_archives)
    return templates.TemplateResponse(
        request=request,
        name="trajets.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": True,
            "trajets_a_traiter": to_process,
            "trajets_archives": archives,
            "total_a_traiter": total_to_process,
            "total_archives": total_archives,
            "pages_a_traiter": pages_to_process,
            "pages_archives": pages_archives,
            "page_a_traiter": page_a_traiter,
            "page_archives": page_archives,
            "statut_trajet": statut_trajet,
            "nombre_pages_a_traiter": pages_to_process,
            "nombre_pages_archives": pages_archives,
            "total_a_traiter": total_to_process,
            "total_archives": total_archives,
            "page_a_traiter": min(page_a_traiter, pages_to_process),
            "page_archives": min(page_archives, pages_archives),
        },
    )


@router.post("/api/trajets")
async def creer_trajet(
    request: Request,
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
):
    payload = await request.json()
    nom = (payload.get("nom") or "").strip() or None
    mission_id = payload.get("mission_id")
    mission = None
    if mission_id is not None:
        mission = db.get(Mission, int(mission_id))
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission introuvable.")
        if mission.statut not in MISSIONS_RECEVABLES:
            raise HTTPException(status_code=409, detail="Une mission terminée ou annulée ne peut pas recevoir de trajet.")
        if mission.trajet is not None:
            raise HTTPException(status_code=409, detail="Cette mission possède déjà un trajet.")

    steps_payload = payload.get("etapes") or []
    if not steps_payload:
        raise HTTPException(status_code=422, detail="Un trajet doit contenir au moins une étape.")
    carte_ids = {int(step["carte_id"]) for step in steps_payload}
    if len(carte_ids) != 1:
        raise HTTPException(status_code=422, detail="Toutes les étapes doivent appartenir au même plan.")
    carte = db.get(Carte, next(iter(carte_ids)))
    if carte is None:
        raise HTTPException(status_code=404, detail="Carte introuvable.")

    trajet = Trajet(nom=nom, mission=mission, carte=carte)
    try:
        if payload.get("nombre_cases") is not None:
            trajet.nombre_cases = int(payload["nombre_cases"])
        if payload.get("pm_estimes") is not None:
            trajet.pm_estimes = Decimal(str(payload["pm_estimes"]))
    except (TypeError, ValueError, InvalidOperation):
        raise HTTPException(status_code=422, detail="Les estimations du trajet sont invalides.")
    db.add(trajet)
    db.flush()

    for position, step in enumerate(payload.get("etapes") or []):
        carte_id = int(step["carte_id"])
        carte = db.get(Carte, carte_id)
        if carte is None:
            raise HTTPException(status_code=404, detail="Carte introuvable.")
        x = int(step["x"])
        y = int(step["y"])
        if not (0 <= x < carte.largeur and 0 <= y < carte.hauteur):
            raise HTTPException(status_code=422, detail="Coordonnée hors de la carte.")
        etape = EtapeTrajet(
            trajet=trajet,
            carte=carte,
            position=position,
            x=x,
            y=y,
            commentaire=_normaliser_commentaire_etape(step.get("commentaire")),
        )
        db.add(etape)
        db.flush()
        if "commandes" in step:
            _definir_commandes_etape(db, trajet, etape, step["commandes"])
        else:
            _associer_commandes(db, trajet, etape)

    trajet.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(trajet)
    return {
        "id": trajet.id,
        "statut": statut_trajet(trajet),
        "etapes": [{"id": etape.id, "position": etape.position} for etape in trajet.etapes],
    }


@router.get("/api/trajets/{trajet_id}")
def obtenir_trajet(
    trajet_id: int,
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
):
    trajet = _charger_trajet(db, trajet_id)
    return {
        "id": trajet.id,
        "nom": trajet.nom,
        "mission_id": trajet.mission_id,
        "statut": statut_trajet(trajet),
        "updated_at": trajet.updated_at.isoformat(),
        "etapes": [
            {
                "id": etape.id,
                "position": etape.position,
                "carte_id": etape.carte_id,
                "carte_code": etape.carte.code,
                "x": etape.x,
                "y": etape.y,
                "commentaire": etape.commentaire,
                "commandes": [
                    {"id": commande.id, "reference": commande.reference_commande}
                    for commande in etape.commandes
                ],
            }
            for etape in trajet.etapes
        ],
        "destinations": [
            {
                "id": commande.id,
                "reference": commande.reference_commande,
                "carte_id": commande.carte_id,
                "x": commande.coord_x,
                "y": commande.coord_y,
            }
            for commande in (trajet.mission.commandes if trajet.mission else [])
            if commande.carte_id is not None and commande.coord_x is not None and commande.coord_y is not None
        ],
        "commandes_mission": [
            {
                "id": commande.id,
                "reference": commande.reference_commande,
                "intitule": commande.intitule,
            }
            for commande in (trajet.mission.commandes if trajet.mission else [])
        ],
    }


@router.put("/api/trajets/{trajet_id}")
async def modifier_trajet(
    trajet_id: int,
    request: Request,
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
):
    trajet = _charger_trajet(db, trajet_id)
    payload = await request.json()
    if "nom" in payload:
        trajet.nom = (payload["nom"] or "").strip() or None
    try:
        if "nombre_cases" in payload:
            trajet.nombre_cases = (
                int(payload["nombre_cases"]) if payload["nombre_cases"] is not None else None
            )
        if "pm_estimes" in payload:
            trajet.pm_estimes = (
                Decimal(str(payload["pm_estimes"]))
                if payload["pm_estimes"] is not None
                else None
            )
    except (TypeError, ValueError, InvalidOperation):
        raise HTTPException(status_code=422, detail="Les estimations du trajet sont invalides.")
    steps_payload = payload.get("etapes") or []
    if not steps_payload:
        raise HTTPException(status_code=422, detail="Un trajet doit contenir au moins une étape.")
    carte_ids = {int(step["carte_id"]) for step in steps_payload}
    if len(carte_ids) != 1:
        raise HTTPException(status_code=422, detail="Toutes les étapes doivent appartenir au même plan.")
    carte_unique = db.get(Carte, next(iter(carte_ids)))
    if carte_unique is None:
        raise HTTPException(status_code=404, detail="Carte introuvable.")

    existing_by_id = {etape.id: etape for etape in trajet.etapes}
    kept_ids: set[int] = set()
    temporary_position_base = max((etape.position for etape in trajet.etapes), default=-1) + 1000
    for index, etape in enumerate(trajet.etapes):
        etape.position = temporary_position_base + index
    db.flush()

    for position, step in enumerate(steps_payload):
        carte_id = int(step["carte_id"])
        carte = db.get(Carte, carte_id)
        if carte is None:
            raise HTTPException(status_code=404, detail="Carte introuvable.")
        if carte.id != carte_unique.id:
            raise HTTPException(status_code=422, detail="Toutes les étapes doivent appartenir au même plan.")
        x = int(step["x"])
        y = int(step["y"])
        if not (0 <= x < carte.largeur and 0 <= y < carte.hauteur):
            raise HTTPException(status_code=422, detail="Coordonnée hors de la carte.")
        try:
            etape_id = int(step["id"]) if step.get("id") is not None else None
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="Identifiant d’étape invalide.")
        etape = existing_by_id.get(etape_id)
        if etape is None:
            if etape_id is not None:
                raise HTTPException(status_code=422, detail="Cette étape n’appartient pas au trajet.")
            etape = EtapeTrajet(trajet=trajet)
            db.add(etape)
        etape.position = position
        etape.carte = carte
        etape.x = x
        etape.y = y
        if "commentaire" in step:
            etape.commentaire = _normaliser_commentaire_etape(step["commentaire"])
        db.flush()
        kept_ids.add(etape.id)

        if "commandes" in step:
            _definir_commandes_etape(db, trajet, etape, step["commandes"])
        elif etape_id is None:
            _associer_commandes(db, trajet, etape)

    for etape in list(trajet.etapes):
        if etape.id not in kept_ids:
            db.delete(etape)

    trajet.carte = carte_unique
    trajet.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(trajet)
    return {
        "id": trajet.id,
        "statut": statut_trajet(trajet),
        "etapes": [{"id": etape.id, "position": etape.position} for etape in trajet.etapes],
    }


@router.post("/api/trajets/{trajet_id}/rattacher")
def rattacher_trajet(
    trajet_id: int,
    mission_id: int = Form(...),
    retour_mission_id: int | None = Form(None),
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
):
    trajet = _charger_trajet(db, trajet_id)
    if trajet.mission_id is not None:
        raise HTTPException(status_code=409, detail="Ce trajet est déjà rattaché à une mission.")
    mission = db.get(Mission, mission_id)
    if mission is None:
        raise HTTPException(status_code=404, detail="Mission introuvable.")
    if mission.statut not in MISSIONS_RECEVABLES:
        raise HTTPException(status_code=409, detail="Une mission terminée ou annulée ne peut pas recevoir de trajet.")
    if mission.trajet is not None:
        raise HTTPException(status_code=409, detail="Cette mission possède déjà un trajet.")

    trajet.mission = mission
    db.flush()
    for etape in trajet.etapes:
        _associer_commandes(db, trajet, etape)
    trajet.updated_at = datetime.now(timezone.utc)
    db.commit()
    destination = (
        f"/admin/missions/{mission.id}"
        if retour_mission_id == mission.id
        else "/trajets"
    )
    return RedirectResponse(url=destination, status_code=303)


@router.post("/api/trajets/{trajet_id}/detacher")
def detacher_trajet(
    trajet_id: int,
    retour_mission_id: int | None = None,
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
):
    trajet = _charger_trajet(db, trajet_id)
    if trajet.mission_id is None:
        raise HTTPException(status_code=409, detail="Ce trajet n’est pas rattaché à une mission.")
    mission_id = trajet.mission_id
    trajet.mission = None
    db.flush()
    for etape in trajet.etapes:
        etape.commandes = []
    trajet.updated_at = datetime.now(timezone.utc)
    db.commit()
    destination = (
        f"/admin/missions/{mission_id}"
        if retour_mission_id == mission_id
        else "/trajets"
    )
    return RedirectResponse(url=destination, status_code=303)


@router.post("/api/trajets/{trajet_id}/supprimer")
def supprimer_trajet(
    trajet_id: int,
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
):
    trajet = _charger_trajet(db, trajet_id)
    if trajet.mission_id is not None or statut_trajet(trajet) != "brouillon":
        raise HTTPException(
            status_code=409,
            detail="Seuls les trajets brouillons sans mission peuvent être supprimés."
        )

    db.delete(trajet)
    db.commit()
    return RedirectResponse(url="/trajets", status_code=303)


@router.put("/api/trajets/{trajet_id}/etapes/{etape_id}/commandes")
async def modifier_associations_etape(
    trajet_id: int,
    etape_id: int,
    request: Request,
    utilisateur=Depends(exiger_acces_preparation_itineraires),
    db: Session = Depends(get_db),
):
    trajet = _charger_trajet(db, trajet_id)
    if trajet.mission is None:
        raise HTTPException(status_code=409, detail="Cette opération nécessite une mission rattachée.")
    etape = next((item for item in trajet.etapes if item.id == etape_id), None)
    if etape is None:
        raise HTTPException(status_code=404, detail="Cette étape n’appartient pas au trajet.")

    payload = await request.json()
    ids = {int(value) for value in payload.get("commande_ids", [])}
    valid_ids = {
        commande.id
        for commande in db.scalars(
            select(Commande).where(Commande.mission_id == trajet.mission_id)
        ).all()
    }
    if not ids <= valid_ids:
        raise HTTPException(status_code=422, detail="Une commande ne appartient pas à la mission du trajet.")

    etape.commandes = (
        db.scalars(select(Commande).where(Commande.id.in_(ids))).all()
        if ids
        else []
    )
    trajet.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"etape_id": etape.id, "commande_ids": sorted(ids)}

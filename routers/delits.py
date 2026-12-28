from datetime import date
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.models import Delit, Personnage, Utilisateur
from dependencies.auth import exiger_admin
from routers.templates import templates


router = APIRouter()

TYPES_DELIT = {
    "agression_coursier": "Agression d'un coursier",
    "meurtre_coursier": "Meurtre d'un coursier",
    "mauvais_payeur": "Mauvais payeur",
    "autre": "Autre",
}
STATUTS_DELIT = {
    "brouillon": "Brouillon",
    "actif": "Actif",
    "acquitte": "Acquitté",
    "abandonne": "Abandonné",
}
NOMBRE_DELITS_PAR_PAGE = 20


def _obtenir_delit(db: Session, delit_id: int) -> Delit:
    delit = db.scalar(
        select(Delit)
        .options(selectinload(Delit.personnage))
        .where(Delit.id == delit_id)
    )
    if delit is None:
        raise HTTPException(status_code=404, detail="Délit introuvable.")
    return delit


def _charger_personnages(db: Session) -> list[Personnage]:
    return db.scalars(
        select(Personnage).order_by(
            func.lower(Personnage.nom), Personnage.matricule
        )
    ).all()


def _resoudre_personnage(
    db: Session,
    recherche: str,
    nouveau_matricule: str,
    nouveau_nom: str,
    creer_personnage: bool,
    createur_id: int,
) -> tuple[Personnage | None, str | None]:
    recherche = recherche.strip()
    nouveau_matricule = nouveau_matricule.strip()
    nouveau_nom = nouveau_nom.strip()

    if recherche:
        valeur = recherche.lower()
        correspondances = db.scalars(
            select(Personnage).where(
                (func.lower(Personnage.matricule) == valeur)
                | (func.lower(Personnage.nom) == valeur)
            )
        ).all()
        if len(correspondances) > 1:
            return None, (
                "Plusieurs personnages correspondent à cette recherche. "
                "Utilisez leur matricule pour les distinguer."
            )
        if correspondances:
            return correspondances[0], None

    if not creer_personnage:
        if recherche:
            return None, (
                "Aucun personnage ne correspond. Cochez la case de création "
                "et renseignez son nom et son matricule."
            )
        return None, (
            "Recherchez un personnage existant ou cochez la case de création "
            "et renseignez son nom et son matricule."
        )
    if not nouveau_matricule or not nouveau_nom:
        return None, (
            "Pour créer un personnage, son nom et son matricule sont obligatoires."
        )
    if len(nouveau_matricule) > 50:
        return None, "Le matricule du personnage ne peut pas dépasser 50 caractères."
    if len(nouveau_nom) > 100:
        return None, "Le nom du personnage ne peut pas dépasser 100 caractères."

    matricule_existant = db.scalars(
        select(Personnage).where(
            func.lower(Personnage.matricule) == nouveau_matricule.lower()
        )
    ).first()
    if matricule_existant is not None:
        return None, (
            "Ce matricule appartient déjà à un personnage. "
            "Recherchez-le par son matricule."
        )

    return Personnage(
        matricule=nouveau_matricule,
        nom=nouveau_nom,
        utilisateur_id=None,
        cree_par_utilisateur_id=createur_id,
    ), None


def _rendre_formulaire(
    request: Request,
    administrateur: Utilisateur,
    db: Session,
    *,
    mode: str,
    values: dict[str, object],
    erreur: str | None = None,
    delit_id: int | None = None,
    status_code: int = 200,
):
    return templates.TemplateResponse(
        request=request,
        name="admin_delit_form.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "mode": mode,
            "delit_id": delit_id,
            "personnages": _charger_personnages(db),
            "types_delit": TYPES_DELIT,
            "statuts_delit": STATUTS_DELIT,
            "values": values,
            "erreur": erreur,
        },
        status_code=status_code,
    )


def _valider_champs(
    db: Session,
    personnage_id: int | None,
    intitule: str,
    motif: str,
    date_debut: str,
    date_fin: str,
    dedommagement_po: str,
    type_delit: str,
    note_interne: str,
    statut: str,
) -> tuple[dict[str, object] | None, str | None]:
    intitule = intitule.strip()
    if not intitule:
        return None, "L’intitulé du délit est obligatoire."
    if len(intitule) > 150:
        return None, "L’intitulé ne peut pas dépasser 150 caractères."
    if personnage_id is not None and db.get(Personnage, personnage_id) is None:
        return None, "Le personnage sélectionné est introuvable."
    if type_delit not in TYPES_DELIT:
        return None, "Le type de délit sélectionné est invalide."
    if statut not in STATUTS_DELIT:
        return None, "Le statut sélectionné est invalide."

    dates: dict[str, date | None] = {}
    for field, raw_value, label in (
        ("date_debut", date_debut, "La date de début"),
        ("date_fin", date_fin, "La date de fin"),
    ):
        try:
            dates[field] = date.fromisoformat(raw_value) if raw_value else None
        except ValueError:
            return None, f"{label} est invalide."
    if (
        dates["date_debut"] is not None
        and dates["date_fin"] is not None
        and dates["date_fin"] < dates["date_debut"]
    ):
        return None, "La date de fin doit être égale ou postérieure à la date de début."

    montant: int | None = None
    montant_saisi = dedommagement_po.strip()
    if montant_saisi:
        if not montant_saisi.isascii() or not montant_saisi.isdigit():
            return None, "Le dédommagement doit être un nombre entier de PO."
        montant = int(montant_saisi)
        if montant > 2_147_483_647:
            return None, "Le dédommagement dépasse le montant maximal autorisé."

    return {
        "personnage_id": personnage_id,
        "intitule": intitule,
        "motif": motif.strip() or None,
        "date_debut": dates["date_debut"],
        "date_fin": dates["date_fin"],
        "dedommagement_po": montant,
        "type": type_delit,
        "note_interne": note_interne.strip() or None,
        "statut": statut,
    }, None


def _valeurs_formulaire(
    personnage_id: int = 0,
    intitule: str = "",
    motif: str = "",
    date_debut: str = "",
    date_fin: str = "",
    dedommagement_po: str = "",
    type_delit: str = "",
    note_interne: str = "",
    statut: str = "brouillon",
    personnage_lookup: str = "",
    nouveau_personnage_matricule: str = "",
    nouveau_personnage_nom: str = "",
    creer_personnage: bool = False,
) -> dict[str, object]:
    return {
        "personnage_id": personnage_id,
        "intitule": intitule,
        "motif": motif,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "dedommagement_po": dedommagement_po,
        "type": type_delit,
        "note_interne": note_interne,
        "statut": statut,
        "personnage_lookup": personnage_lookup,
        "nouveau_personnage_matricule": nouveau_personnage_matricule,
        "nouveau_personnage_nom": nouveau_personnage_nom,
        "creer_personnage": creer_personnage,
    }


def _date_formulaire(valeur: date | None) -> str:
    return valeur.isoformat() if valeur is not None else ""


def _charger_page(
    db: Session,
    statut: str | None,
    page: int,
) -> tuple[list[Delit], int, int]:
    condition = Delit.statut == statut if statut else Delit.statut != "actif"
    total = db.scalar(
        select(func.count()).select_from(Delit).where(condition)
    ) or 0
    nombre_pages = max(
        1, (total + NOMBRE_DELITS_PAR_PAGE - 1) // NOMBRE_DELITS_PAR_PAGE
    )
    page = min(max(page, 1), nombre_pages)
    delits = db.scalars(
        select(Delit)
        .options(selectinload(Delit.personnage))
        .where(condition)
        .order_by(
            Delit.date_debut.is_(None),
            Delit.date_debut.desc(),
            Delit.id.desc(),
        )
        .offset((page - 1) * NOMBRE_DELITS_PAR_PAGE)
        .limit(NOMBRE_DELITS_PAR_PAGE)
    ).all()
    return delits, total, page


def _pagination(
    *,
    total: int,
    page: int,
    page_actifs: int,
    page_autres: int,
    cible: str,
) -> dict[str, object]:
    nombre_pages = max(
        1, (total + NOMBRE_DELITS_PAR_PAGE - 1) // NOMBRE_DELITS_PAR_PAGE
    )

    def page_url(numero_page: int) -> str:
        return "/admin/delits?" + urlencode({
            "page_actifs": (
                numero_page if cible == "actifs" else page_actifs
            ),
            "page_autres": (
                numero_page if cible == "autres" else page_autres
            ),
        })

    return {
        "page": page,
        "nombre_pages": nombre_pages,
        "total": total,
        "precedent": page_url(page - 1) if page > 1 else None,
        "suivant": page_url(page + 1) if page < nombre_pages else None,
    }


@router.get("/admin/delits")
def liste_delits(
    request: Request,
    page_actifs: int = 1,
    page_autres: int = 1,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    delits_actifs, total_actifs, page_actifs = _charger_page(
        db, "actif", page_actifs
    )
    autres_delits, total_autres, page_autres = _charger_page(
        db, None, page_autres
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_delits.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "delits_actifs": delits_actifs,
            "autres_delits": autres_delits,
            "types_delit": TYPES_DELIT,
            "statuts_delit": STATUTS_DELIT,
            "pagination_actifs": _pagination(
                total=total_actifs,
                page=page_actifs,
                page_actifs=page_actifs,
                page_autres=page_autres,
                cible="actifs",
            ),
            "pagination_autres": _pagination(
                total=total_autres,
                page=page_autres,
                page_actifs=page_actifs,
                page_autres=page_autres,
                cible="autres",
            ),
        },
    )


@router.get("/admin/delits/nouveau")
def formulaire_nouveau_delit(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    return _rendre_formulaire(
        request,
        administrateur,
        db,
        mode="creation",
        values=_valeurs_formulaire(),
    )


@router.post("/admin/delits")
def creer_delit(
    request: Request,
    personnage_lookup: str = Form(""),
    nouveau_personnage_matricule: str = Form(""),
    nouveau_personnage_nom: str = Form(""),
    creer_personnage: bool = Form(False),
    intitule: str = Form(...),
    motif: str = Form(""),
    date_debut: str = Form(""),
    date_fin: str = Form(""),
    dedommagement_po: str = Form(""),
    type_delit: str = Form(...),
    note_interne: str = Form(""),
    statut: str = Form(...),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    values = _valeurs_formulaire(
        intitule=intitule,
        motif=motif,
        date_debut=date_debut,
        date_fin=date_fin,
        dedommagement_po=dedommagement_po,
        type_delit=type_delit,
        note_interne=note_interne,
        statut=statut,
        personnage_lookup=personnage_lookup,
        nouveau_personnage_matricule=nouveau_personnage_matricule,
        nouveau_personnage_nom=nouveau_personnage_nom,
        creer_personnage=creer_personnage,
    )
    personnage, erreur = _resoudre_personnage(
        db,
        personnage_lookup,
        nouveau_personnage_matricule,
        nouveau_personnage_nom,
        creer_personnage,
        administrateur.id,
    )
    if erreur:
        return _rendre_formulaire(
            request, administrateur, db, mode="creation",
            values=values, erreur=erreur, status_code=400,
        )
    if personnage is None:
        return _rendre_formulaire(
            request, administrateur, db, mode="creation",
            values=values,
            erreur="Le personnage n’a pas pu être déterminé.",
            status_code=400,
        )
    personnage_id = personnage.id
    champs, erreur = _valider_champs(
        db, personnage_id, intitule, motif, date_debut, date_fin,
        dedommagement_po, type_delit, note_interne, statut,
    )
    if erreur:
        return _rendre_formulaire(
            request, administrateur, db, mode="creation",
            values=values, erreur=erreur, status_code=400,
        )
    champs.pop("personnage_id")
    delit = Delit(personnage=personnage, **champs)
    db.add(delit)
    db.flush()
    delit_id = delit.id
    db.commit()
    return RedirectResponse(
        url=f"/admin/delits/{delit_id}", status_code=303
    )


@router.get("/admin/delits/{delit_id}")
def detail_delit(
    request: Request,
    delit_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    delit = _obtenir_delit(db, delit_id)
    return templates.TemplateResponse(
        request=request,
        name="admin_delit_detail.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "delit": delit,
            "types_delit": TYPES_DELIT,
            "statuts_delit": STATUTS_DELIT,
        },
    )


@router.get("/admin/delits/{delit_id}/modifier")
def formulaire_modifier_delit(
    request: Request,
    delit_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    delit = _obtenir_delit(db, delit_id)
    values = _valeurs_formulaire(
        personnage_id=delit.personnage_id,
        intitule=delit.intitule,
        motif=delit.motif or "",
        date_debut=_date_formulaire(delit.date_debut),
        date_fin=_date_formulaire(delit.date_fin),
        dedommagement_po=(
            str(delit.dedommagement_po)
            if delit.dedommagement_po is not None else ""
        ),
        type_delit=delit.type,
        note_interne=delit.note_interne or "",
        statut=delit.statut,
    )
    return _rendre_formulaire(
        request,
        administrateur,
        db,
        mode="modification",
        values=values,
        delit_id=delit.id,
    )


@router.post("/admin/delits/{delit_id}/modifier")
def modifier_delit(
    request: Request,
    delit_id: int,
    personnage_id: int = Form(...),
    intitule: str = Form(...),
    motif: str = Form(""),
    date_debut: str = Form(""),
    date_fin: str = Form(""),
    dedommagement_po: str = Form(""),
    type_delit: str = Form(...),
    note_interne: str = Form(""),
    statut: str = Form(...),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    delit = _obtenir_delit(db, delit_id)
    values = _valeurs_formulaire(
        personnage_id, intitule, motif, date_debut, date_fin,
        dedommagement_po, type_delit, note_interne, statut,
    )
    champs, erreur = _valider_champs(
        db, personnage_id, intitule, motif, date_debut, date_fin,
        dedommagement_po, type_delit, note_interne, statut,
    )
    if erreur:
        return _rendre_formulaire(
            request, administrateur, db, mode="modification",
            values=values, erreur=erreur, delit_id=delit_id,
            status_code=400,
        )
    for champ, valeur in champs.items():
        setattr(delit, champ, valeur)
    db.commit()
    return RedirectResponse(
        url=f"/admin/delits/{delit_id}", status_code=303
    )

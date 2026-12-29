from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from database.annonce_config import ILLUSTRATIONS_ANNONCE, STATUTS_ANNONCE
from database.annonce_html import nettoyer_description_annonce
from database.connexion import get_db
from database.models import Annonce, Utilisateur
from dependencies.auth import exiger_admin
from routers.templates import templates


router = APIRouter()


def _obtenir_annonce(db: Session, annonce_id: int) -> Annonce:
    annonce = db.get(Annonce, annonce_id)
    if annonce is None:
        raise HTTPException(status_code=404, detail="Annonce introuvable.")
    return annonce


def _valider_champs(
    titre: str,
    description: str,
    date_publication: str,
    illustration: str,
    statut: str,
) -> tuple[dict[str, object] | None, str | None]:
    titre = titre.strip()
    description = nettoyer_description_annonce(description).strip()
    if not titre:
        return None, "Le titre de l’annonce est obligatoire."
    if len(titre) > 150:
        return None, "Le titre ne peut pas dépasser 150 caractères."
    if illustration not in ILLUSTRATIONS_ANNONCE:
        return None, "L’illustration sélectionnée est invalide."
    if statut not in STATUTS_ANNONCE:
        return None, "Le statut sélectionné est invalide."
    try:
        date_saisie = date.fromisoformat(date_publication)
    except ValueError:
        return None, "La date de publication est invalide."

    return {
        "titre": titre,
        "description": description or None,
        "date_publication": date_saisie,
        "illustration": illustration,
        "statut": statut,
    }, None


def _rendre_formulaire(
    request: Request,
    administrateur: Utilisateur,
    *,
    mode: str,
    values: dict[str, object],
    erreur: str | None = None,
    annonce_id: int | None = None,
    status_code: int = 200,
):
    return templates.TemplateResponse(
        request=request,
        name="admin_annonce_form.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "mode": mode,
            "annonce_id": annonce_id,
            "values": values,
            "erreur": erreur,
            "statuts_annonce": STATUTS_ANNONCE,
            "illustrations_annonce": ILLUSTRATIONS_ANNONCE,
        },
        status_code=status_code,
    )


def _values_formulaire(
    *,
    titre: str = "",
    description: str = "",
    date_publication: str = "",
    illustration: str = "Wanted Humain",
    statut: str = "brouillon",
) -> dict[str, str]:
    return {
        "titre": titre,
        "description": nettoyer_description_annonce(description),
        "date_publication": date_publication,
        "illustration": illustration,
        "statut": statut,
    }


def _date_formulaire(valeur: date) -> str:
    return valeur.isoformat()


@router.get("/admin/annonces")
def liste_annonces(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    annonces = db.scalars(
        select(Annonce).order_by(
            Annonce.date_publication.desc(),
            Annonce.id.desc(),
        )
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="admin_annonces.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "annonces_publiees": [
                annonce for annonce in annonces if annonce.statut == "publiee"
            ],
            "annonces_brouillons": [
                annonce for annonce in annonces if annonce.statut == "brouillon"
            ],
            "annonces_archivees": [
                annonce for annonce in annonces if annonce.statut == "archivee"
            ],
            "statuts_annonce": STATUTS_ANNONCE,
        },
    )


@router.get("/admin/annonces/nouvelle")
def formulaire_nouvelle_annonce(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin),
):
    return _rendre_formulaire(
        request,
        administrateur,
        mode="creation",
        values=_values_formulaire(),
    )


@router.post("/admin/annonces")
def creer_annonce(
    request: Request,
    titre: str = Form(...),
    description: str = Form(""),
    date_publication: str = Form(...),
    illustration: str = Form(...),
    statut: str = Form(...),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    values = _values_formulaire(
        titre=titre,
        description=description,
        date_publication=date_publication,
        illustration=illustration,
        statut=statut,
    )
    champs, erreur = _valider_champs(
        titre, description, date_publication, illustration, statut
    )
    if erreur:
        return _rendre_formulaire(
            request,
            administrateur,
            mode="creation",
            values=values,
            erreur=erreur,
            status_code=400,
        )
    if champs is None:
        raise RuntimeError("La validation n’a fourni aucun champ.")

    annonce = Annonce(**champs)
    db.add(annonce)
    db.commit()
    return RedirectResponse(url="/admin/annonces", status_code=303)


@router.get("/admin/annonces/{annonce_id}/modifier")
def formulaire_modifier_annonce(
    request: Request,
    annonce_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    annonce = _obtenir_annonce(db, annonce_id)
    return _rendre_formulaire(
        request,
        administrateur,
        mode="modification",
        annonce_id=annonce.id,
        values=_values_formulaire(
            titre=annonce.titre,
            description=annonce.description or "",
            date_publication=_date_formulaire(annonce.date_publication),
            illustration=annonce.illustration,
            statut=annonce.statut,
        ),
    )


@router.post("/admin/annonces/{annonce_id}/modifier")
def modifier_annonce(
    request: Request,
    annonce_id: int,
    titre: str = Form(...),
    description: str = Form(""),
    date_publication: str = Form(...),
    illustration: str = Form(...),
    statut: str = Form(...),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    annonce = _obtenir_annonce(db, annonce_id)
    values = _values_formulaire(
        titre=titre,
        description=description,
        date_publication=date_publication,
        illustration=illustration,
        statut=statut,
    )
    champs, erreur = _valider_champs(
        titre, description, date_publication, illustration, statut
    )
    if erreur:
        return _rendre_formulaire(
            request,
            administrateur,
            mode="modification",
            annonce_id=annonce.id,
            values=values,
            erreur=erreur,
            status_code=400,
        )
    if champs is None:
        raise RuntimeError("La validation n’a fourni aucun champ.")

    for nom, valeur in champs.items():
        setattr(annonce, nom, valeur)
    db.commit()
    return RedirectResponse(url="/admin/annonces", status_code=303)

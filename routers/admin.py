from urllib.parse import urlencode, urlsplit

from argon2 import PasswordHasher
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.map_config import CARTES_ADMINISTRABLES
from database.personnage_catalog import (
    CLANS,
    PORTRAIT_DEFAULT,
    PORTRAIT_INITIAL,
    PORTRAITS_PAR_CLAN,
    famille_portrait,
    portrait_est_autorise,
)
from database.models import (
    Affectation,
    Carte,
    CaseCarte,
    Coursier,
    Delit,
    Grade,
    Mission,
    Personnage,
    ParametresTarification,
    Tresorerie,
    Utilisateur
)
from dependencies.auth import (
    exiger_acces_preparation_itineraires,
    exiger_admin,
    exiger_connexion,
    peut_modifier_informations_personnage,
)
from routers.personnage_sort import cle_tri_matricule
from routers.delits import STATUTS_DELIT, TYPES_DELIT
from routers.templates import templates


router = APIRouter()


NOM_TRESOR_MR = "Trésor de faction Médiéval Relais"
NOM_PARAMETRES_MR = "Médiéval Relais"


def _requete_coursiers(recherche: str = ""):
    requete = (
        select(Coursier)
        .join(Coursier.personnage)
        .options(
            selectinload(Coursier.grade),
            selectinload(Coursier.personnage)
            .selectinload(Personnage.compte)
        )
        .order_by(func.lower(Personnage.nom), Personnage.matricule)
    )
    recherche = recherche.strip()
    if recherche:
        motif = f"%{recherche}%"
        requete = requete.where(
            or_(
                Personnage.nom.ilike(motif),
                Personnage.matricule.ilike(motif),
            )
        )
    return requete


def _entier_non_negatif(valeur: str, libelle: str) -> int:
    texte = str(valeur).strip()
    if not texte.isdigit():
        raise HTTPException(
            status_code=400,
            detail=f"{libelle} doit être un nombre entier positif ou nul.",
        )
    nombre = int(texte)
    if nombre < 0:
        raise HTTPException(
            status_code=400,
            detail=f"{libelle} ne peut pas être négatif.",
        )
    return nombre


def _obtenir_tresorerie(db: Session) -> Tresorerie:
    tresorerie = db.scalar(
        select(Tresorerie).where(Tresorerie.nom == NOM_TRESOR_MR)
    )
    if tresorerie is None:
        tresorerie = Tresorerie(nom=NOM_TRESOR_MR, solde_po=0)
        db.add(tresorerie)
        db.commit()
        db.refresh(tresorerie)
    return tresorerie


def _obtenir_parametres(db: Session) -> ParametresTarification:
    parametres = db.scalar(
        select(ParametresTarification).where(
            ParametresTarification.nom == NOM_PARAMETRES_MR
        )
    )
    if parametres is None:
        parametres = ParametresTarification(
            nom=NOM_PARAMETRES_MR,
            premier_colis=8,
            supplement_deuxieme_colis=4,
            supplement_troisieme_colis=3,
            pm_par_po=3,
        )
        db.add(parametres)
        db.commit()
        db.refresh(parametres)
    return parametres


def frais_distance_pm(pm_parcourus: int, pm_par_po: int) -> int:
    if pm_parcourus < 0:
        raise ValueError("Le nombre de PM parcourus ne peut pas être négatif.")
    if pm_par_po <= 0:
        raise ValueError("Le nombre de PM par PO doit être strictement positif.")
    return (2 * pm_parcourus + pm_par_po) // (2 * pm_par_po)
hasher = PasswordHasher()
TERRAINS_AUTORISES = frozenset({
    "plain",
    "desert",
    "forest",
    "deep_forest",
    "sea",
    "deep_water",
    "coal",
    "cloud",
    "mountain",
    "snow",
    "road",
    "city",
})


def _obtenir_joueur(db: Session, joueur_id: int) -> Utilisateur:
    joueur = db.scalar(
        select(Utilisateur).where(
            Utilisateur.id == joueur_id,
            Utilisateur.role == "coursier"
        )
    )
    if joueur is None:
        raise HTTPException(status_code=404, detail="Joueur introuvable.")
    return joueur


def _lister_joueurs(db: Session) -> list[Utilisateur]:
    return db.scalars(
        select(Utilisateur)
        .where(Utilisateur.role == "coursier")
        .order_by(Utilisateur.is_active.desc(), Utilisateur.username)
    ).all()


def _obtenir_personnage(db: Session, personnage_id: int) -> Personnage:
    personnage = db.scalar(
        select(Personnage)
        .options(
            selectinload(Personnage.compte),
            selectinload(Personnage.coursier).selectinload(Coursier.grade),
            selectinload(Personnage.client),
            selectinload(Personnage.createur),
            selectinload(Personnage.carte)
        )
        .where(Personnage.id == personnage_id)
    )
    if personnage is None:
        raise HTTPException(
            status_code=404,
            detail="Personnage introuvable."
        )
    return personnage


def _resoudre_position_personnage(
    db: Session,
    coord_x_brut: str,
    coord_y_brut: str,
    carte_id_brut: str
) -> tuple[int | None, int | None, int | None, str | None]:
    coord_x_brut = coord_x_brut.strip()
    coord_y_brut = coord_y_brut.strip()
    carte_id_brut = carte_id_brut.strip()
    if not coord_x_brut and not coord_y_brut and not carte_id_brut:
        return None, None, None, None
    if not coord_x_brut or not coord_y_brut or not carte_id_brut:
        return None, None, None, (
            "X, Y et le plan doivent être renseignés ensemble."
        )

    try:
        coord_x = int(coord_x_brut)
        coord_y = int(coord_y_brut)
        carte_id = int(carte_id_brut)
    except ValueError:
        return None, None, None, "Les coordonnées ou le plan sont invalides."
    if coord_x < 0 or coord_y < 0:
        return None, None, None, "Les coordonnées doivent être positives ou nulles."

    carte = db.get(Carte, carte_id)
    if carte is None:
        return None, None, None, "Le plan sélectionné est introuvable."
    if coord_x >= carte.largeur or coord_y >= carte.hauteur:
        return None, None, None, (
            f"Les coordonnées dépassent les limites de la carte {carte.nom} "
            f"({carte.largeur} × {carte.hauteur})."
        )
    return coord_x, coord_y, carte.id, None


def _verifier_occupation_personnage(
    db: Session,
    personnage_id: int | None,
    utilisateur_id: int | None,
    coord_x: int | None,
    coord_y: int | None,
    carte_id: int | None,
) -> str | None:
    if (
        coord_x is None
        or coord_y is None
        or carte_id is None
    ):
        return None
    carte_verrouillee = db.scalar(
        select(Carte.id)
        .where(Carte.id == carte_id)
        .with_for_update()
    )
    if carte_verrouillee is None:
        return "Le plan sélectionné n’est plus disponible."
    requete = (
        select(Personnage.id)
        .where(
            or_(
                Personnage.utilisateur_id.is_not(None),
                Personnage.clan == "Portail",
            ),
            Personnage.coord_x == coord_x,
            Personnage.coord_y == coord_y,
            Personnage.carte_id == carte_id,
        )
        .limit(1)
    )
    if personnage_id is not None:
        requete = requete.where(Personnage.id != personnage_id)
    if db.scalar(requete) is not None:
        return (
            "Cette case est déjà occupée par un autre personnage. "
            "Les coordonnées existantes n’ont pas été modifiées."
        )
    return None


def _resoudre_informations_personnage(
    clan_brut: str,
    niveau_brut: str,
    faction_brut: str,
    image_url_brut: str,
) -> tuple[str | None, int | None, str | None, str | None, str | None]:
    clan = clan_brut.strip() or None
    faction = faction_brut.strip() or None
    image_url = image_url_brut.strip() or None
    if len(faction or "") > 100:
        return None, None, None, None, "La faction ne peut pas dépasser 100 caractères."
    if clan is not None and clan not in CLANS:
        return None, None, None, None, "Le clan sélectionné est invalide."

    niveau = None
    if niveau_brut.strip():
        try:
            niveau = int(niveau_brut)
        except ValueError:
            return None, None, None, None, "Le niveau doit être un nombre entier."
        if niveau < 1 or niveau > 15:
            return None, None, None, None, "Le niveau doit être compris entre 1 et 15."

    if clan is None:
        image_url = None
    elif not image_url:
        image_url = PORTRAIT_INITIAL[clan]
    elif image_url and not portrait_est_autorise(clan, image_url):
        return None, None, None, None, (
            "Le portrait sélectionné n’appartient pas au catalogue autorisé du clan."
        )
    return clan, niveau, faction, image_url, None


def _obtenir_grade_optionnel(
    db: Session,
    grade_id: str
) -> tuple[int | None, str | None]:
    grade_id = grade_id.strip()
    if not grade_id:
        return None, None

    try:
        identifiant = int(grade_id)
    except ValueError:
        return None, "Le grade sélectionné est invalide."

    if db.get(Grade, identifiant) is None:
        return None, "Le grade sélectionné est introuvable."

    return identifiant, None


def _obtenir_joueur_optionnel(
    db: Session,
    joueur_id: str
) -> tuple[int | None, str | None]:
    joueur_id = joueur_id.strip()
    if not joueur_id:
        return None, None

    try:
        identifiant = int(joueur_id)
    except ValueError:
        return None, "Le joueur sélectionné est invalide."

    try:
        joueur = _obtenir_joueur(db, identifiant)
    except HTTPException:
        return None, "Le joueur sélectionné est introuvable."
    return joueur.id, None


def _erreur_unicite_matricule(
    db: Session,
    matricule: str,
    personnage_id: int | None = None
) -> str | None:
    conditions = [Personnage.matricule == matricule]
    if personnage_id is not None:
        conditions.append(Personnage.id != personnage_id)
    if db.scalar(select(Personnage.id).where(*conditions)) is not None:
        return "Ce matricule est déjà utilisé."
    return None


def _chercher_personnages_disponibles(
    db: Session,
    recherche: str
) -> list[Personnage]:
    recherche = recherche.strip()
    if not recherche:
        return []

    motif = f"%{recherche}%"
    return db.scalars(
        select(Personnage)
        .where(
            Personnage.utilisateur_id.is_(None),
            or_(
                Personnage.nom.ilike(motif),
                Personnage.matricule.ilike(motif)
            )
        )
        .order_by(func.lower(Personnage.nom), Personnage.matricule)
        .limit(20)
    ).all()


def _rendre_formulaire_joueur(
    request: Request,
    administrateur: Utilisateur,
    mode: str,
    username: str = "",
    email: str = "",
    joueur_id: int | None = None,
    erreur: str | None = None,
    status_code: int = 200
):
    return templates.TemplateResponse(
        request=request,
        name="admin_joueur_form.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "mode": mode,
            "username": username,
            "email": email,
            "joueur_id": joueur_id,
            "erreur": erreur
        },
        status_code=status_code
    )


def _rendre_formulaire_personnage(
    request: Request,
    administrateur: Utilisateur,
    db: Session,
    mode: str,
    matricule: str = "",
    nom: str = "",
    joueur_id: int | str | None = None,
    grade_id: str = "",
    personnage_id: int | None = None,
    coord_x: str = "",
    coord_y: str = "",
    carte_id: str = "",
    clan: str = "",
    niveau: str = "",
    faction: str = "",
    image_url: str = "",
    erreur: str | None = None,
    status_code: int = 200,
    personnage_existant: bool | None = None,
    recherche_personnage: str = "",
    personnage_existant_id: str = ""
):
    creation_depuis_joueur = mode == "creation" and joueur_id is not None
    if personnage_existant is None:
        personnage_existant = creation_depuis_joueur
    recherche_personnage = recherche_personnage.strip()

    return templates.TemplateResponse(
        request=request,
        name="admin_personnage_form.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "mode": mode,
            "matricule": matricule,
            "nom": nom,
            "joueur_id": str(joueur_id) if joueur_id is not None else "",
            "grade_id": grade_id,
            "personnage_id": personnage_id,
            "coord_x": coord_x,
            "coord_y": coord_y,
            "carte_id": carte_id,
            "clan": clan,
            "niveau": niveau,
            "faction": faction,
            "image_url": image_url or PORTRAIT_DEFAULT,
            "clans": CLANS,
            "portraits_par_clan": PORTRAITS_PAR_CLAN,
            "portrait_default": PORTRAIT_DEFAULT,
            "creation_depuis_joueur": creation_depuis_joueur,
            "personnage_existant": personnage_existant,
            "recherche_personnage": recherche_personnage,
            "personnage_existant_id": personnage_existant_id,
            "personnages_existants": (
                _chercher_personnages_disponibles(db, recherche_personnage)
                if creation_depuis_joueur and recherche_personnage
                else []
            ),
            "erreur": erreur,
            "joueurs": _lister_joueurs(db),
            "grades": db.scalars(select(Grade).order_by(Grade.rang)).all(),
            "cartes": db.scalars(select(Carte).order_by(Carte.nom)).all()
        },
        status_code=status_code
    )


def _erreur_unicite_joueur(
    db: Session,
    username: str,
    email: str,
    joueur_id: int | None = None
) -> str | None:
    conditions = []
    if joueur_id is not None:
        conditions.append(Utilisateur.id != joueur_id)

    login_existant = db.scalar(
        select(Utilisateur.id).where(
            Utilisateur.username == username,
            *conditions
        )
    )
    if login_existant is not None:
        return "Ce login est déjà utilisé."

    email_existant = db.scalar(
        select(Utilisateur.id).where(
            Utilisateur.email == email,
            *conditions
        )
    )
    if email_existant is not None:
        return "Cette adresse e-mail est déjà utilisée."

    return None


class CasePeinte(BaseModel):
    x: int = Field(strict=True, ge=0)
    y: int = Field(strict=True, ge=0)
    terrain_code: str = Field(strict=True, min_length=1, max_length=40)
    variant: int = Field(strict=True, ge=1, le=4)


class CarteAvecCases(BaseModel):
    id: int
    code: str
    nom: str
    largeur: int
    hauteur: int
    cases: list[CasePeinte]


class PositionPersonnage(BaseModel):
    x: int = Field(strict=True, ge=0)
    y: int = Field(strict=True, ge=0)
    plan: str = Field(strict=True, min_length=1, max_length=40)


class PositionPersonnageEnregistree(BaseModel):
    id: int
    nom: str
    matricule: str
    x: int
    y: int
    plan: str


def _est_meme_origine(request: Request) -> bool:
    origine = request.headers.get("origin")
    est_referer = origine is None
    if origine is None:
        origine = request.headers.get("referer")
    if origine is None:
        return False

    try:
        source = urlsplit(origine)
        source_port = source.port
        cible_port = request.url.port
    except ValueError:
        return False

    if (
        source.scheme.lower() not in {"http", "https"}
        or source.hostname is None
        or source.username is not None
        or source.password is not None
        or (not est_referer and (
            source.path not in {"", "/"}
            or source.query
            or source.fragment
        ))
    ):
        return False

    scheme = request.url.scheme.lower()
    if source.scheme.lower() != scheme:
        return False

    if source_port is None:
        source_port = 443 if source.scheme.lower() == "https" else 80
    if cible_port is None:
        cible_port = 443 if scheme == "https" else 80
    return (
        source.hostname.lower() == request.url.hostname.lower()
        and source_port == cible_port
    )


def _obtenir_carte_terres_neutres(db: Session) -> Carte:
    carte = db.scalar(
        select(Carte).where(Carte.code == "terres_neutres")
    )
    if carte is None:
        raise HTTPException(
            status_code=404,
            detail="La carte terres_neutres est introuvable."
        )
    return carte


def _obtenir_carte_administrable(db: Session, code: str) -> Carte:
    if code not in CARTES_ADMINISTRABLES:
        raise HTTPException(status_code=404, detail="Carte introuvable.")

    carte = db.scalar(select(Carte).where(Carte.code == code))
    if carte is None:
        raise HTTPException(status_code=404, detail="Carte introuvable.")
    return carte


def _donnees_carte(db: Session, carte: Carte) -> dict:
    cases = db.scalars(
        select(CaseCarte)
        .where(CaseCarte.carte_id == carte.id)
        .order_by(CaseCarte.x, CaseCarte.y)
    ).all()
    return {
        "id": carte.id,
        "code": carte.code,
        "nom": carte.nom,
        "largeur": carte.largeur,
        "hauteur": carte.hauteur,
        "cases": [
            {
                "x": case.x,
                "y": case.y,
                "terrain_code": case.terrain_code,
                "variant": case.variant,
            }
            for case in cases
        ],
    }


def _enregistrer_cases_carte(
    cases: list[CasePeinte],
    request: Request,
    db: Session,
    carte: Carte
) -> dict:
    if not _est_meme_origine(request):
        raise HTTPException(
            status_code=403,
            detail="Origine de la requête non autorisée."
        )

    coordonnees = set()
    for case in cases:
        if case.x >= carte.largeur or case.y >= carte.hauteur:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Coordonnées hors limites pour la case "
                    f"({case.x}, {case.y})."
                )
            )
        if case.terrain_code not in TERRAINS_AUTORISES:
            raise HTTPException(
                status_code=422,
                detail=f"Code de terrain inconnu : {case.terrain_code}."
            )
        coordonnee = (case.x, case.y)
        if coordonnee in coordonnees:
            raise HTTPException(
                status_code=422,
                detail=f"Coordonnées dupliquées : ({case.x}, {case.y})."
            )
        coordonnees.add(coordonnee)

    try:
        db.execute(
            delete(CaseCarte).where(CaseCarte.carte_id == carte.id)
        )
        db.add_all([
            CaseCarte(
                carte_id=carte.id,
                x=case.x,
                y=case.y,
                terrain_code=case.terrain_code,
                variant=case.variant,
            )
            for case in cases
        ])
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "id": carte.id,
        "code": carte.code,
        "nom": carte.nom,
        "largeur": carte.largeur,
        "hauteur": carte.hauteur,
        "cases": cases,
    }


@router.get("/admin/joueurs")
def liste_joueurs(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    comptes_personnages = (
        select(
            Personnage.utilisateur_id.label("joueur_id"),
            func.count(Personnage.id).label("nombre")
        )
        .group_by(Personnage.utilisateur_id)
        .subquery()
    )
    lignes = db.execute(
        select(
            Utilisateur,
            func.coalesce(comptes_personnages.c.nombre, 0)
        )
        .outerjoin(
            comptes_personnages,
            comptes_personnages.c.joueur_id == Utilisateur.id
        )
        .where(Utilisateur.role == "coursier")
        .order_by(Utilisateur.is_active.desc(), Utilisateur.username)
    ).all()
    joueurs = [ligne[0] for ligne in lignes]
    nombre_personnages_par_joueur = {
        ligne[0].id: ligne[1]
        for ligne in lignes
    }
    return templates.TemplateResponse(
        request=request,
        name="admin_joueurs.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "joueurs": joueurs,
            "nombre_personnages_par_joueur": nombre_personnages_par_joueur
        }
    )


@router.get("/admin/coursiers")
def liste_coursiers(
    request: Request,
    q: str = "",
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    recherche = q.strip()
    coursiers = db.scalars(_requete_coursiers(recherche)).all()
    coursiers.sort(
        key=lambda coursier: cle_tri_matricule(
            coursier.personnage_id,
            coursier.personnage.matricule
        )
    )
    return templates.TemplateResponse(
        request=request,
        name="admin_coursiers.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "coursiers": coursiers,
            "q": recherche
        }
    )


@router.get("/tresorerie")
def tresorerie(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    tresor = _obtenir_tresorerie(db)
    parametres = _obtenir_parametres(db)
    coursiers = db.scalars(_requete_coursiers()).unique().all()
    coursiers.sort(
        key=lambda coursier: cle_tri_matricule(
            coursier.personnage_id,
            coursier.personnage.matricule
        )
    )
    total_general = tresor.solde_po + sum(
        coursier.personnage.po for coursier in coursiers
    )
    return templates.TemplateResponse(
        request=request,
        name="tresorerie.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "tresor": tresor,
            "coursiers": coursiers,
            "parametres": parametres,
            "total_general": total_general,
        },
    )


@router.post("/tresorerie/tresor")
def modifier_tresor(
    solde_po: str = Form(...),
    _: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    montant = _entier_non_negatif(solde_po, "Le solde du Trésor")
    tresor = _obtenir_tresorerie(db)
    tresor.solde_po = montant
    db.commit()
    db.refresh(tresor)
    coursiers = db.scalars(_requete_coursiers()).unique().all()
    total_general = montant + sum(
        coursier.personnage.po for coursier in coursiers
    )
    return JSONResponse({
        "success": True,
        "solde_po": montant,
        "total_general": total_general,
        "message": "Solde du Trésor enregistré.",
    })


@router.post("/tresorerie/personnages/{personnage_id}/po")
def modifier_bourse_personnage(
    personnage_id: int,
    montant: str = Form(...),
    _: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    personnage = db.get(Personnage, personnage_id)
    if personnage is None:
        raise HTTPException(status_code=404, detail="Personnage introuvable.")
    if personnage.coursier is None:
        raise HTTPException(
            status_code=400,
            detail="Ce personnage n'a pas de profil Coursier.",
        )

    solde = _entier_non_negatif(montant, "La bourse du coursier")
    personnage.po = solde
    db.commit()
    db.refresh(personnage)
    tresor = _obtenir_tresorerie(db)
    coursiers = db.scalars(_requete_coursiers()).unique().all()
    total_general = tresor.solde_po + sum(
        coursier.personnage.po for coursier in coursiers
    )
    return JSONResponse({
        "success": True,
        "personnage_id": personnage_id,
        "solde_po": solde,
        "total_general": total_general,
        "message": "Bourse du coursier enregistrée.",
    })


@router.post("/tresorerie/jour-de-paye")
def jour_de_paye(
    _: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    coursiers = db.scalars(_requete_coursiers()).unique().all()
    personnage_ids = sorted({coursier.personnage_id for coursier in coursiers})
    if personnage_ids:
        db.execute(
            update(Personnage)
            .where(Personnage.id.in_(personnage_ids))
            .values(po=Personnage.po + 4)
            .execution_options(synchronize_session=False)
        )
        db.commit()

    db.expire_all()
    coursiers = db.scalars(_requete_coursiers()).unique().all()
    tresor = _obtenir_tresorerie(db)
    bourses = [
        {
            "personnage_id": coursier.personnage_id,
            "solde_po": coursier.personnage.po,
        }
        for coursier in coursiers
    ]
    total_general = tresor.solde_po + sum(
        bourse["solde_po"] for bourse in bourses
    )
    return JSONResponse({
        "success": True,
        "bourses": bourses,
        "total_general": total_general,
        "message": "Jour de paye effectué : 4 PO ajoutés à chaque coursier.",
    })


@router.post("/tresorerie/parametres")
def modifier_parametres(
    premier_colis: str = Form(...),
    supplement_deuxieme_colis: str = Form(...),
    supplement_troisieme_colis: str = Form(...),
    pm_par_po: str = Form(...),
    _: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
):
    premier = _entier_non_negatif(premier_colis, "Le premier colis")
    deuxieme = _entier_non_negatif(
        supplement_deuxieme_colis,
        "Le supplément du deuxième colis",
    )
    troisieme = _entier_non_negatif(
        supplement_troisieme_colis,
        "Le supplément du troisième colis",
    )
    pm = _entier_non_negatif(pm_par_po, "Le nombre de PM par PO")
    if pm <= 0:
        raise HTTPException(
            status_code=400,
            detail="Le nombre de PM par PO doit être strictement positif.",
        )

    parametres = _obtenir_parametres(db)
    parametres.premier_colis = premier
    parametres.supplement_deuxieme_colis = deuxieme
    parametres.supplement_troisieme_colis = troisieme
    parametres.pm_par_po = pm
    db.commit()
    db.refresh(parametres)
    return JSONResponse({
        "success": True,
        "premier_colis": premier,
        "supplement_deuxieme_colis": deuxieme,
        "supplement_troisieme_colis": troisieme,
        "pm_par_po": pm,
        "message": "Paramètres tarifaires enregistrés.",
    })


@router.get("/admin/joueurs/nouveau")
def formulaire_nouveau_joueur(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin)
):
    return _rendre_formulaire_joueur(
        request,
        administrateur,
        mode="creation"
    )


@router.post("/admin/joueurs")
def creer_joueur(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    username = username.strip()
    email = email.strip().lower()

    erreur = None
    status_code = 400
    if not username or not email:
        erreur = "Le login et l’adresse e-mail sont obligatoires."
    elif len(username) > 50:
        erreur = "Le login ne peut pas dépasser 50 caractères."
    elif len(email) > 255:
        erreur = "L’adresse e-mail ne peut pas dépasser 255 caractères."
    else:
        erreur = _erreur_unicite_joueur(db, username, email)
        if erreur:
            status_code = 409

    if erreur:
        return _rendre_formulaire_joueur(
            request,
            administrateur,
            mode="creation",
            username=username,
            email=email,
            erreur=erreur,
            status_code=status_code
        )

    joueur = Utilisateur(
        username=username,
        email=email,
        password_hash=hasher.hash("1234"),
        role="coursier",
        is_active=True
    )
    db.add(joueur)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _rendre_formulaire_joueur(
            request,
            administrateur,
            mode="creation",
            username=username,
            email=email,
            erreur="Ce login ou cette adresse e-mail est déjà utilisé(e).",
            status_code=409
        )

    joueur_id = joueur.id
    return RedirectResponse(
        url=f"/admin/joueurs/{joueur_id}",
        status_code=303
    )


@router.get("/admin/joueurs/{joueur_id}/modifier")
def formulaire_modifier_joueur(
    request: Request,
    joueur_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    joueur = _obtenir_joueur(db, joueur_id)
    return _rendre_formulaire_joueur(
        request,
        administrateur,
        mode="modification",
        username=joueur.username,
        email=joueur.email,
        joueur_id=joueur.id
    )


@router.post("/admin/joueurs/{joueur_id}/modifier")
def modifier_joueur(
    request: Request,
    joueur_id: int,
    username: str = Form(...),
    email: str = Form(...),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    joueur = _obtenir_joueur(db, joueur_id)
    username = username.strip()
    email = email.strip().lower()

    erreur = None
    status_code = 400
    if not username or not email:
        erreur = "Le login et l’adresse e-mail sont obligatoires."
    elif len(username) > 50:
        erreur = "Le login ne peut pas dépasser 50 caractères."
    elif len(email) > 255:
        erreur = "L’adresse e-mail ne peut pas dépasser 255 caractères."
    else:
        erreur = _erreur_unicite_joueur(db, username, email, joueur.id)
        if erreur:
            status_code = 409

    if erreur:
        return _rendre_formulaire_joueur(
            request,
            administrateur,
            mode="modification",
            username=username,
            email=email,
            joueur_id=joueur.id,
            erreur=erreur,
            status_code=status_code
        )

    joueur_id = joueur.id
    joueur.username = username
    joueur.email = email
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _rendre_formulaire_joueur(
            request,
            administrateur,
            mode="modification",
            username=username,
            email=email,
            joueur_id=joueur_id,
            erreur="Ce login ou cette adresse e-mail est déjà utilisé(e).",
            status_code=409
        )

    return RedirectResponse(
        url=f"/admin/joueurs/{joueur_id}",
        status_code=303
    )


@router.post("/admin/joueurs/{joueur_id}/desactiver")
def desactiver_joueur(
    joueur_id: int,
    _: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    joueur = _obtenir_joueur(db, joueur_id)
    joueur.is_active = False
    db.commit()
    return RedirectResponse(
        url=f"/admin/joueurs/{joueur.id}",
        status_code=303
    )


@router.post("/admin/joueurs/{joueur_id}/reactiver")
def reactiver_joueur(
    joueur_id: int,
    _: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    joueur = _obtenir_joueur(db, joueur_id)
    joueur.is_active = True
    db.commit()
    return RedirectResponse(
        url=f"/admin/joueurs/{joueur.id}",
        status_code=303
    )


def _detacher_references_joueur(
    db: Session,
    joueur: Utilisateur
) -> None:
    db.execute(
        update(Personnage)
        .where(Personnage.utilisateur_id == joueur.id)
        .values(utilisateur_id=None)
    )
    db.execute(
        update(Personnage)
        .where(Personnage.cree_par_utilisateur_id == joueur.id)
        .values(cree_par_utilisateur_id=None)
    )
    db.execute(
        update(Mission)
        .where(Mission.cree_par_utilisateur_id == joueur.id)
        .values(cree_par_utilisateur_id=None)
    )
    db.execute(
        update(Affectation)
        .where(Affectation.validee_par_utilisateur_id == joueur.id)
        .values(validee_par_utilisateur_id=None)
    )


@router.post("/admin/joueurs/{joueur_id}/supprimer")
def supprimer_joueur(
    joueur_id: int,
    db: Session = Depends(get_db),
    _: Utilisateur = Depends(exiger_admin)
):
    joueur = _obtenir_joueur(db, joueur_id)
    try:
        _detacher_references_joueur(db, joueur)
        db.delete(joueur)
        db.commit()
    except IntegrityError:
        db.rollback()
        return RedirectResponse(
            url=f"/admin/joueurs/{joueur_id}?suppression_refusee=1",
            status_code=303
        )

    return RedirectResponse(url="/admin/joueurs", status_code=303)


@router.get("/admin/joueurs/{joueur_id}")
def fiche_joueur(
    request: Request,
    joueur_id: int,
    suppression_refusee: bool = False,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    joueur = _obtenir_joueur(db, joueur_id)
    personnages = db.scalars(
        select(Personnage)
        .options(
            selectinload(Personnage.coursier).selectinload(Coursier.grade),
            selectinload(Personnage.client)
        )
        .where(Personnage.utilisateur_id == joueur.id)
        .order_by(Personnage.matricule, Personnage.id)
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="admin_joueur_detail.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "joueur": joueur,
            "personnages": personnages,
            "erreur_suppression": (
                "La suppression a échoué car des données liées subsistent. "
                "Aucune modification n’a été conservée."
                if suppression_refusee
                else None
            )
        }
    )


@router.get("/admin/personnages")
def liste_personnages(
    request: Request,
    clan: str = "",
    nom: str = "",
    page: int = 1,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    clan = clan.strip()
    nom = nom.strip()
    if clan and clan not in CLANS:
        raise HTTPException(
            status_code=422,
            detail="Le filtre clan sélectionné est invalide."
        )

    conditions = []
    if clan:
        conditions.append(Personnage.clan == clan)
    if nom:
        conditions.append(
            func.lower(Personnage.nom).contains(
                nom.lower(),
                autoescape=True
            )
        )

    matricules = [
        (personnage_id, matricule)
        for personnage_id, matricule in db.execute(
            select(Personnage.id, Personnage.matricule).where(*conditions)
        ).all()
    ]

    matricules.sort(
        key=lambda personnage: cle_tri_matricule(
            personnage[0], personnage[1]
        )
    )
    total = len(matricules)
    nombre_personnages_par_page = 20
    nombre_pages = max(
        1,
        (total + nombre_personnages_par_page - 1)
        // nombre_personnages_par_page
    )
    page = min(max(page, 1), nombre_pages)
    debut_page = (page - 1) * nombre_personnages_par_page
    identifiants_page = [
        personnage_id
        for personnage_id, _ in matricules[
            debut_page:debut_page + nombre_personnages_par_page
        ]
    ]
    if identifiants_page:
        personnages_par_id = {
            personnage.id: personnage
            for personnage in db.scalars(
                select(Personnage)
                .options(
                    selectinload(Personnage.compte),
                    selectinload(Personnage.coursier).selectinload(Coursier.grade),
                    selectinload(Personnage.client)
                )
                .where(Personnage.id.in_(identifiants_page))
            ).all()
        }
        personnages = [
            personnages_par_id[personnage_id]
            for personnage_id in identifiants_page
        ]
    else:
        personnages = []

    def page_url(page_number: int) -> str:
        return "/admin/personnages?" + urlencode({
            "clan": clan,
            "nom": nom,
            "page": page_number
        })

    return templates.TemplateResponse(
        request=request,
        name="admin_personnages.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "personnages": personnages,
            "clans": CLANS,
            "filtres": {"clan": clan, "nom": nom},
            "pagination": {
                "page": page,
                "nombre_pages": nombre_pages,
                "total": total,
                "precedent": page_url(page - 1) if page > 1 else None,
                "suivant": (
                    page_url(page + 1) if page < nombre_pages else None
                )
            }
        }
    )


@router.get("/admin/personnages/nouveau")
def formulaire_nouveau_personnage(
    request: Request,
    joueur_id: int | None = None,
    recherche_personnage: str = "",
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    if joueur_id is not None:
        _obtenir_joueur(db, joueur_id)
    return _rendre_formulaire_personnage(
        request,
        administrateur,
        db,
        mode="creation",
        joueur_id=joueur_id,
        recherche_personnage=recherche_personnage
    )


@router.post("/admin/personnages")
def creer_personnage(
    request: Request,
    matricule: str = Form(""),
    nom: str = Form(""),
    joueur_id: str = Form(""),
    grade_id: str = Form(""),
    coord_x: str = Form(""),
    coord_y: str = Form(""),
    carte_id: str = Form(""),
    clan: str = Form(""),
    niveau: str = Form(""),
    faction: str = Form(""),
    image_url: str = Form(""),
    personnage_existant: bool = Form(False),
    personnage_existant_id: str = Form(""),
    recherche_personnage: str = Form(""),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    matricule = matricule.strip()
    nom = nom.strip()
    recherche_personnage = recherche_personnage.strip()
    erreur = None
    status_code = 400

    joueur_id_valide, erreur_joueur = _obtenir_joueur_optionnel(db, joueur_id)
    if erreur_joueur is not None:
        erreur = erreur_joueur

    if personnage_existant:
        if erreur is None and joueur_id_valide is None:
            erreur = "Sélectionnez un joueur pour associer le personnage."
        if erreur is None and not personnage_existant_id.strip():
            erreur = "Sélectionnez un personnage déjà enregistré."

        if erreur is None:
            try:
                personnage_id_selectionne = int(personnage_existant_id)
            except ValueError:
                erreur = "Le personnage sélectionné est invalide."
            else:
                try:
                    association = db.execute(
                        update(Personnage)
                        .where(
                            Personnage.id == personnage_id_selectionne,
                            Personnage.utilisateur_id.is_(None)
                        )
                        .values(utilisateur_id=joueur_id_valide)
                    )
                    if association.rowcount != 1:
                        db.rollback()
                        erreur = (
                            "Ce personnage est introuvable ou déjà associé à "
                            "un compte."
                        )
                        status_code = 409
                    else:
                        db.commit()
                        return RedirectResponse(
                            url=f"/admin/joueurs/{joueur_id_valide}",
                            status_code=303
                        )
                except IntegrityError:
                    db.rollback()
                    erreur = (
                        "Ce personnage vient d’être associé à un compte. "
                        "Actualisez la recherche avant de réessayer."
                    )
                    status_code = 409

        return _rendre_formulaire_personnage(
            request,
            administrateur,
            db,
            mode="creation",
            joueur_id=joueur_id,
            erreur=erreur,
            status_code=status_code,
            personnage_existant=True,
            recherche_personnage=recherche_personnage,
            personnage_existant_id=personnage_existant_id
        )

    if not matricule or not nom:
        if erreur is None:
            erreur = "Le matricule et le nom sont obligatoires."
    elif len(matricule) > 50:
        if erreur is None:
            erreur = "Le matricule ne peut pas dépasser 50 caractères."
    elif len(nom) > 100:
        if erreur is None:
            erreur = "Le nom ne peut pas dépasser 100 caractères."
    elif erreur is None:
        erreur = _erreur_unicite_matricule(db, matricule)
        if erreur:
            status_code = 409

    grade_id_valide, erreur_grade = _obtenir_grade_optionnel(db, grade_id)
    if erreur is None and erreur_grade is not None:
        erreur = erreur_grade
    coord_x_valide, coord_y_valide, carte_id_valide, erreur_position = (
        _resoudre_position_personnage(db, coord_x, coord_y, carte_id)
    )
    if erreur is None and erreur_position is not None:
        erreur = erreur_position
    if erreur is None:
        erreur = _verifier_occupation_personnage(
            db,
            None,
            joueur_id_valide,
            coord_x_valide,
            coord_y_valide,
            carte_id_valide,
        )
    clan_valide, niveau_valide, faction_valide, image_url_valide, erreur_infos = (
        _resoudre_informations_personnage(
            clan,
            niveau,
            faction,
            image_url,
        )
    )
    if erreur is None and erreur_infos is not None:
        erreur = erreur_infos

    if erreur:
        return _rendre_formulaire_personnage(
            request,
            administrateur,
            db,
            mode="creation",
            matricule=matricule,
            nom=nom,
            joueur_id=joueur_id,
            grade_id=grade_id,
            coord_x=coord_x,
            coord_y=coord_y,
            carte_id=carte_id,
            clan=clan,
            niveau=niveau,
            faction=faction,
            image_url=image_url,
            erreur=erreur,
            status_code=status_code,
            personnage_existant=False,
            recherche_personnage=recherche_personnage
        )

    personnage = Personnage(
        matricule=matricule,
        nom=nom,
        coord_x=coord_x_valide,
        coord_y=coord_y_valide,
        carte_id=carte_id_valide,
        utilisateur_id=joueur_id_valide,
        cree_par_utilisateur_id=administrateur.id,
        clan=clan_valide,
        niveau=niveau_valide,
        faction=faction_valide,
        image_url=image_url_valide,
        coursier=(
            Coursier(grade_id=grade_id_valide)
            if grade_id_valide is not None
            else None
        )
    )
    db.add(personnage)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _rendre_formulaire_personnage(
            request,
            administrateur,
            db,
            mode="creation",
            matricule=matricule,
            nom=nom,
            joueur_id=joueur_id,
            grade_id=grade_id,
            coord_x=coord_x,
            coord_y=coord_y,
            carte_id=carte_id,
            clan=clan,
            niveau=niveau,
            faction=faction,
            image_url=image_url,
            erreur="Le matricule est déjà utilisé ou une référence n’est plus valide.",
            status_code=409,
            personnage_existant=False,
            recherche_personnage=recherche_personnage
        )

    if joueur_id_valide is not None:
        return RedirectResponse(
            url=f"/admin/joueurs/{joueur_id_valide}",
            status_code=303
        )
    return RedirectResponse(url=f"/admin/personnages/{personnage.id}", status_code=303)


@router.get("/admin/personnages/{personnage_id}/modifier")
def formulaire_modifier_personnage(
    request: Request,
    personnage_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    personnage = _obtenir_personnage(db, personnage_id)
    return _rendre_formulaire_personnage(
        request,
        administrateur,
        db,
        mode="modification",
        matricule=personnage.matricule,
        nom=personnage.nom,
        joueur_id=personnage.utilisateur_id,
        grade_id=(
            str(personnage.coursier.grade_id)
            if personnage.coursier is not None
            else ""
        ),
        coord_x=(
            str(personnage.coord_x)
            if personnage.coord_x is not None
            else ""
        ),
        coord_y=(
            str(personnage.coord_y)
            if personnage.coord_y is not None
            else ""
        ),
        carte_id=(
            str(personnage.carte_id)
            if personnage.carte_id is not None
            else ""
        ),
        clan=personnage.clan or "",
        niveau=str(personnage.niveau) if personnage.niveau is not None else "",
        faction=personnage.faction or "",
        image_url=personnage.image_url or "",
        personnage_id=personnage.id
    )


@router.post("/admin/personnages/{personnage_id}/modifier")
def modifier_personnage(
    request: Request,
    personnage_id: int,
    matricule: str = Form(...),
    nom: str = Form(...),
    joueur_id: str = Form(""),
    grade_id: str = Form(""),
    coord_x: str = Form(""),
    coord_y: str = Form(""),
    carte_id: str = Form(""),
    clan: str = Form(""),
    niveau: str = Form(""),
    faction: str = Form(""),
    image_url: str = Form(""),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    personnage = _obtenir_personnage(db, personnage_id)
    matricule = matricule.strip()
    nom = nom.strip()
    erreur = None
    status_code = 400
    if not matricule or not nom:
        erreur = "Le matricule et le nom sont obligatoires."
    elif len(matricule) > 50:
        erreur = "Le matricule ne peut pas dépasser 50 caractères."
    elif len(nom) > 100:
        erreur = "Le nom ne peut pas dépasser 100 caractères."
    else:
        erreur = _erreur_unicite_matricule(db, matricule, personnage.id)
        if erreur:
            status_code = 409

    joueur_id_valide, erreur_joueur = _obtenir_joueur_optionnel(db, joueur_id)
    if erreur is None and erreur_joueur is not None:
        erreur = erreur_joueur
    grade_id_valide, erreur_grade = _obtenir_grade_optionnel(db, grade_id)
    if erreur is None and erreur_grade is not None:
        erreur = erreur_grade
    coord_x_valide, coord_y_valide, carte_id_valide, erreur_position = (
        _resoudre_position_personnage(db, coord_x, coord_y, carte_id)
    )
    if erreur is None and erreur_position is not None:
        erreur = erreur_position
    if erreur is None:
        erreur = _verifier_occupation_personnage(
            db,
            personnage.id,
            joueur_id_valide,
            coord_x_valide,
            coord_y_valide,
            carte_id_valide,
        )
    clan_valide, niveau_valide, faction_valide, image_url_valide, erreur_infos = (
        _resoudre_informations_personnage(
            clan,
            niveau,
            faction,
            image_url,
        )
    )
    if erreur is None and erreur_infos is not None:
        erreur = erreur_infos
    if (
        erreur is None
        and grade_id_valide is None
        and personnage.coursier is not None
        and db.scalar(
            select(Affectation.id)
            .where(Affectation.coursier_id == personnage.coursier.id)
            .limit(1)
        ) is not None
    ):
        erreur = (
            "Le profil Coursier ne peut pas être retiré car il possède "
            "des affectations de mission."
        )

    if erreur:
        return _rendre_formulaire_personnage(
            request,
            administrateur,
            db,
            mode="modification",
            matricule=matricule,
            nom=nom,
            joueur_id=joueur_id,
            grade_id=grade_id,
            coord_x=coord_x,
            coord_y=coord_y,
            carte_id=carte_id,
            clan=clan,
            niveau=niveau,
            faction=faction,
            image_url=image_url,
            personnage_id=personnage.id,
            erreur=erreur,
            status_code=status_code
        )

    personnage_id = personnage.id
    personnage.matricule = matricule
    personnage.nom = nom
    personnage.coord_x = coord_x_valide
    personnage.coord_y = coord_y_valide
    personnage.carte_id = carte_id_valide
    personnage.utilisateur_id = joueur_id_valide
    personnage.clan = clan_valide
    personnage.niveau = niveau_valide
    personnage.faction = faction_valide
    personnage.image_url = image_url_valide
    if grade_id_valide is None:
        if personnage.coursier is not None:
            db.delete(personnage.coursier)
    elif personnage.coursier is None:
        personnage.coursier = Coursier(grade_id=grade_id_valide)
    else:
        personnage.coursier.grade_id = grade_id_valide
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _rendre_formulaire_personnage(
            request,
            administrateur,
            db,
            mode="modification",
            matricule=matricule,
            nom=nom,
            joueur_id=joueur_id,
            grade_id=grade_id,
            coord_x=coord_x,
            coord_y=coord_y,
            carte_id=carte_id,
            personnage_id=personnage_id,
            erreur="Le matricule est déjà utilisé ou une référence n’est plus valide.",
            status_code=409
        )

    return RedirectResponse(
        url=f"/admin/personnages/{personnage_id}",
        status_code=303
    )


@router.get("/admin/personnages/{personnage_id}")
def fiche_personnage(
    request: Request,
    personnage_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    personnage = _obtenir_personnage(db, personnage_id)
    delits = db.scalars(
        select(Delit)
        .where(Delit.personnage_id == personnage.id)
        .order_by(
            Delit.date_debut.is_(None),
            Delit.date_debut.desc(),
            Delit.id.desc(),
        )
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="admin_personnage_detail.html",
        context={
            "utilisateur": administrateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "personnage": personnage,
            "delits": delits,
            "types_delit": TYPES_DELIT,
            "statuts_delit": STATUTS_DELIT,
            "sur_liste_rouge": any(
                delit.statut == "actif" for delit in delits
            ),
        }
    )


@router.get(
    "/api/admin/cartes/terres_neutres",
    response_model=CarteAvecCases,
    dependencies=[Depends(exiger_acces_preparation_itineraires)]
)
def lire_carte_terres_neutres(
    db: Session = Depends(get_db)
):
    return _donnees_carte(db, _obtenir_carte_terres_neutres(db))


@router.get(
    "/api/admin/cartes/{code}",
    response_model=CarteAvecCases,
    dependencies=[Depends(exiger_acces_preparation_itineraires)]
)
def lire_carte_administrable(
    code: str,
    db: Session = Depends(get_db)
):
    return _donnees_carte(db, _obtenir_carte_administrable(db, code))


@router.post("/api/personnages/{personnage_id}/informations")
def modifier_informations_personnage(
    personnage_id: int,
    clan: str = Form(""),
    niveau: str = Form(""),
    faction: str = Form(""),
    image_url: str = Form(""),
    utilisateur: Utilisateur = Depends(exiger_connexion),
    db: Session = Depends(get_db),
):
    personnage = _obtenir_personnage(db, personnage_id)
    if not peut_modifier_informations_personnage(utilisateur, personnage, db):
        raise HTTPException(
            status_code=403,
            detail="Vous ne pouvez modifier que les informations de vos personnages.",
        )
    clan_valide, niveau_valide, faction_valide, image_url_valide, erreur = (
        _resoudre_informations_personnage(
            clan,
            niveau,
            faction,
            image_url,
        )
    )
    if erreur:
        raise HTTPException(status_code=400, detail=erreur)
    personnage.clan = clan_valide
    personnage.niveau = niveau_valide
    personnage.faction = faction_valide
    personnage.image_url = image_url_valide
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Les informations n’ont pas pu être enregistrées.")
    return {"id": personnage.id}


@router.get(
    "/api/cartes/{code}/personnages",
    dependencies=[Depends(exiger_acces_preparation_itineraires)]
)
def lire_personnages_carte(code: str, db: Session = Depends(get_db)):
    carte = _obtenir_carte_administrable(db, code)
    personnages = db.scalars(
        select(Personnage)
        .options(selectinload(Personnage.compte))
        .where(
            or_(
                Personnage.utilisateur_id.is_not(None),
                Personnage.clan == "Portail",
            ),
            Personnage.carte_id == carte.id,
            Personnage.coord_x.is_not(None),
            Personnage.coord_y.is_not(None),
        )
    ).all()
    resultat = []
    for personnage in personnages:
        image_url = personnage.image_url
        groupe = famille_portrait(image_url)
        if (
            not personnage.clan
            or not image_url
            or not portrait_est_autorise(personnage.clan, image_url)
        ):
            image_url = PORTRAIT_DEFAULT
            groupe = None
        resultat.append({
            "id": personnage.id,
            "nom": personnage.nom,
            "matricule": personnage.matricule,
            "x": personnage.coord_x,
            "y": personnage.coord_y,
            "clan": personnage.clan,
            "niveau": personnage.niveau,
            "faction": personnage.faction,
            "image_url": image_url,
            "famille": groupe,
        })
    return {"personnages": resultat}


@router.patch(
    "/api/personnages/{personnage_id}/position",
    response_model=PositionPersonnageEnregistree,
    dependencies=[Depends(exiger_admin)]
)
def deplacer_personnage(
    personnage_id: int,
    position: PositionPersonnage,
    request: Request,
    db: Session = Depends(get_db)
):
    if not _est_meme_origine(request):
        raise HTTPException(
            status_code=403,
            detail="Origine de la requête non autorisée."
        )
    if position.plan not in CARTES_ADMINISTRABLES:
        raise HTTPException(status_code=404, detail="Plan introuvable.")

    personnage = db.scalar(
        select(Personnage)
        .where(Personnage.id == personnage_id)
        .with_for_update()
    )
    if personnage is None:
        raise HTTPException(status_code=404, detail="Personnage introuvable.")

    carte = db.scalar(
        select(Carte)
        .where(Carte.code == position.plan)
        .with_for_update()
    )
    if carte is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Plan introuvable.")

    coord_x, coord_y, carte_id, erreur = _resoudre_position_personnage(
        db,
        str(position.x),
        str(position.y),
        str(carte.id)
    )
    if erreur:
        db.rollback()
        raise HTTPException(status_code=400, detail=erreur)

    erreur_occupation = _verifier_occupation_personnage(
        db,
        personnage.id,
        personnage.utilisateur_id,
        coord_x,
        coord_y,
        carte_id
    )
    if erreur_occupation:
        db.rollback()
        raise HTTPException(status_code=409, detail=erreur_occupation)

    personnage.coord_x = coord_x
    personnage.coord_y = coord_y
    personnage.carte_id = carte_id
    resultat = {
        "id": personnage.id,
        "nom": personnage.nom,
        "matricule": personnage.matricule,
        "x": coord_x,
        "y": coord_y,
        "plan": carte.code
    }
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Le déplacement n’a pas pu être enregistré."
        )
    return resultat


@router.put(
    "/api/admin/cartes/{code}",
    response_model=CarteAvecCases,
    dependencies=[Depends(exiger_admin)]
)
def enregistrer_carte(
    code: str,
    cases: list[CasePeinte],
    request: Request,
    db: Session = Depends(get_db)
):
    carte = _obtenir_carte_administrable(db, code)
    return _enregistrer_cases_carte(cases, request, db, carte)


@router.get("/admin/cartes")
def administration_cartes(
    request: Request,
    utilisateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db),
    code: str = "terres_neutres"
):
    if code not in CARTES_ADMINISTRABLES:
        code = "terres_neutres"

    return templates.TemplateResponse(
        request=request,
        name="admin_cartes.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "cartes": db.scalars(
                select(Carte)
                .where(Carte.code.in_(CARTES_ADMINISTRABLES))
                .order_by(Carte.nom)
            ).all(),
            "carte_selectionnee": code
        }
    )


@router.get("/admin/test")
def test_admin(
    utilisateur: Utilisateur = Depends(exiger_admin)
):
    return {
        "message": "Accès administrateur autorisé !",
        "utilisateur": utilisateur.username
    }

import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.models import (
    Carte,
    CaseCarte,
    Client,
    Commande,
    Coursier,
    EtapeTrajet,
    Mission,
    Personnage,
    Trajet,
    TypeMission,
    Utilisateur,
    generer_reference_commande
)
from dependencies.auth import (
    exiger_acces_commandes,
    exiger_admin,
    obtenir_utilisateur_connecte,
    peut_gerer_affectations,
    peut_gerer_clients,
    peut_preparer_itineraires
)
from routers.clients import resoudre_client
from routers.templates import templates


router = APIRouter()
SERVICES_COMMANDE = {
    "achat": "Achat",
    "course_objet": "Course d’objet",
    "course_or": "Course d’or",
    "revente_confiee": "Revente confiée",
    "pret": "Prêt"
}
STATUTS_COMMANDE = {
    "en_attente": "En attente",
    "devis_envoye": "Devis envoyé",
    "devis_signe": "Devis Signé",
    "confiee": "Confié",
    "refusee": "Refusée",
    "terminee": "Terminée",
    "perdue": "Perdue"
}
STATUTS_COMMANDE_AVANT_DEVIS_SIGNE = frozenset({
    "en_attente",
    "devis_envoye"
})
REFERENCE_COMMANDE_PATTERN = re.compile(r"MR-[A-Z0-9]{8}")
CSRF_SESSION_KEY = "commande_signature_csrf"
STATUTS_SUIVI_LIVRAISON = frozenset({
    "devis_envoye",
    "devis_signe",
    "confiee",
})


@dataclass
class DonneesCommande:
    numero_commande: int | None
    reference_commande: str | None
    intitule: str
    service: str
    statut: str
    client: Client | None
    date_demande: datetime | None
    mission: Mission | None
    nom_article: str | None
    montant_article: int | None
    frais_course_base: int | None
    frais_distance: int | None
    frais_livraison: int | None
    carte: Carte | None
    coord_x: int | None
    coord_y: int | None
    mot_client: str | None
    coursier: Coursier | None
    date_prise_en_charge: datetime | None
    date_cloture: datetime | None
    nombre_cases: int | None
    delai_estime: str | None
    pm_estimes: Decimal | None
    erreur: str | None


def _normaliser_reference_commande(reference: str) -> str:
    return reference.strip().upper()


def _reference_commande_valide(reference: str) -> bool:
    return REFERENCE_COMMANDE_PATTERN.fullmatch(reference) is not None


def _commande_peut_generer_message_client(statut: str) -> bool:
    return statut in STATUTS_COMMANDE_AVANT_DEVIS_SIGNE


def _generer_reference_unique(db: Session) -> str:
    for _ in range(10):
        reference = generer_reference_commande()
        existe = db.scalar(
            select(Commande.id)
            .where(Commande.reference_commande == reference)
            .limit(1)
        )
        if existe is None:
            return reference
    raise RuntimeError("Impossible de générer une référence de commande unique.")


def _est_collision_reference_commande(erreur: IntegrityError) -> bool:
    original = erreur.orig
    diagnostic = getattr(original, "diag", None)
    if getattr(diagnostic, "constraint_name", None) == "uq_commandes_reference_commande":
        return True
    return (
        "uq_commandes_reference_commande" in str(original)
        or "commandes.reference_commande" in str(original)
    )


def _contexte_navigation(utilisateur: Utilisateur, db: Session) -> dict:
    return {
        "peut_preparer_itineraires": peut_preparer_itineraires(utilisateur, db),
        "peut_gerer_affectations": peut_gerer_affectations(utilisateur, db),
        "peut_gerer_clients": peut_gerer_clients(utilisateur, db)
    }


def _charger_personnages_client(db: Session) -> list[Personnage]:
    return db.scalars(
        select(Personnage)
        .options(selectinload(Personnage.client))
        .order_by(func.lower(Personnage.nom), Personnage.matricule)
    ).all()


def _charger_coursiers(db: Session) -> list[Coursier]:
    return db.scalars(
        select(Coursier)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .options(selectinload(Coursier.personnage))
        .order_by(func.lower(Personnage.nom), Personnage.matricule)
    ).all()


def _charger_missions_livraison(db: Session) -> list[Mission]:
    return db.scalars(
        select(Mission)
        .join(TypeMission, Mission.type_mission_id == TypeMission.id)
        .options(selectinload(Mission.type_mission))
        .where(TypeMission.code == "livraison")
        .order_by(Mission.created_at.desc(), Mission.id.desc())
    ).all()


def _charger_commande(db: Session, commande_id: int) -> Commande:
    commande = db.scalar(
        select(Commande)
        .options(
            selectinload(Commande.client).selectinload(Client.personnage),
            selectinload(Commande.mission),
            selectinload(Commande.carte),
            selectinload(Commande.coursier).selectinload(Coursier.personnage)
        )
        .where(Commande.id == commande_id)
    )
    if commande is None:
        raise HTTPException(status_code=404, detail="Commande introuvable.")
    return commande


def _rendre_formulaire_commande(
    request: Request,
    utilisateur: Utilisateur,
    db: Session,
    mode: str,
    numero_commande: str = "",
    reference_commande: str = "",
    intitule: str = "",
    service: str = "achat",
    statut: str = "en_attente",
    client_lookup: str = "",
    nouveau_client_matricule: str = "",
    nouveau_client_nom: str = "",
    client_description: str = "",
    creer_client_pour_personnage: bool = False,
    date_demande: str | None = None,
    mission_id: str = "",
    nom_article: str = "",
    montant_article: str = "",
    frais_course_base: str = "",
    frais_distance: str = "",
    frais_livraison: str = "",
    carte_id: str = "",
    coord_x: str = "",
    coord_y: str = "",
    mot_client: str = "",
    coursier_lookup: str = "",
    date_prise_en_charge: str = "",
    date_cloture: str = "",
    nombre_cases: str = "",
    delai_estime: str = "",
    pm_estimes: str = "",
    commande_id: int | None = None,
    erreur: str | None = None,
    status_code: int = 200
):
    if date_demande is None:
        date_demande = datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M")

    return templates.TemplateResponse(
        request=request,
        name="commande_form.html",
        context={
            "utilisateur": utilisateur,
            **_contexte_navigation(utilisateur, db),
            "mode": mode,
            "numero_commande": numero_commande,
            "reference_commande": reference_commande,
            "intitule": intitule,
            "service": service,
            "statut": statut,
            "client_lookup": client_lookup,
            "nouveau_client_matricule": nouveau_client_matricule,
            "nouveau_client_nom": nouveau_client_nom,
            "client_description": client_description,
            "creer_client_pour_personnage": creer_client_pour_personnage,
            "date_demande": date_demande,
            "mission_id": mission_id,
            "nom_article": nom_article,
            "montant_article": montant_article,
            "frais_course_base": frais_course_base,
            "frais_distance": frais_distance,
            "frais_livraison": frais_livraison,
            "carte_id": carte_id,
            "coord_x": coord_x,
            "coord_y": coord_y,
            "mot_client": mot_client,
            "coursier_lookup": coursier_lookup,
            "date_prise_en_charge": date_prise_en_charge,
            "date_cloture": date_cloture,
            "nombre_cases": nombre_cases,
            "delai_estime": delai_estime,
            "pm_estimes": pm_estimes,
            "commande_id": commande_id,
            "erreur": erreur,
            "services_commande": SERVICES_COMMANDE,
            "statuts_commande": STATUTS_COMMANDE,
            "personnages_client": _charger_personnages_client(db),
            "coursiers": _charger_coursiers(db),
            "missions_livraison": _charger_missions_livraison(db),
            "cartes": db.scalars(select(Carte).order_by(Carte.nom)).all()
        },
        status_code=status_code
    )


def _resoudre_coursier(
    db: Session,
    recherche: str
) -> tuple[Coursier | None, str | None]:
    recherche = recherche.strip()
    if not recherche:
        return None, None

    valeur = recherche.lower()
    coursiers = db.scalars(
        select(Coursier)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .options(selectinload(Coursier.personnage))
        .where(
            or_(
                func.lower(Personnage.matricule) == valeur,
                func.lower(Personnage.nom) == valeur
            )
        )
    ).all()
    if not coursiers:
        return None, "Sélectionnez un personnage avec un profil Coursier existant."
    if len(coursiers) > 1:
        return None, (
            "Plusieurs Coursiers correspondent à cette recherche. "
            "Utilisez le matricule pour les distinguer."
        )
    return coursiers[0], None


def _parser_date_heure(
    valeur: str,
    libelle: str,
    obligatoire: bool = False
) -> tuple[datetime | None, str | None]:
    valeur = valeur.strip()
    if not valeur:
        if obligatoire:
            return None, f"{libelle} est obligatoire."
        return None, None

    try:
        date_heure = datetime.fromisoformat(valeur)
    except ValueError:
        return None, f"{libelle} n’est pas une date valide."

    if date_heure.tzinfo is None:
        date_heure = date_heure.astimezone()
    return date_heure.astimezone(timezone.utc), None


def _valider_formulaire_commande(
    db: Session,
    numero_commande: str,
    reference_commande: str,
    commande_id: int | None,
    intitule: str,
    service: str,
    statut: str,
    client_lookup: str,
    nouveau_client_matricule: str,
    nouveau_client_nom: str,
    client_description: str,
    creer_client_pour_personnage: bool,
    createur_id: int,
    date_demande: str,
    mission_id: str,
    nom_article: str,
    montant_article: str,
    frais_course_base: str,
    frais_distance: str,
    frais_livraison: str,
    carte_id: str,
    coord_x: str,
    coord_y: str,
    mot_client: str,
    coursier_lookup: str,
    date_prise_en_charge: str,
    date_cloture: str,
    nombre_cases: str,
    delai_estime: str,
    pm_estimes: str
) -> DonneesCommande:
    erreurs: list[str] = []

    try:
        numero = int(numero_commande.strip())
    except ValueError:
        numero = None
        erreurs.append("Le numéro de commande doit être un nombre entier.")

    reference = _normaliser_reference_commande(reference_commande)
    if not reference:
        if commande_id is not None:
            erreurs.append("La référence de commande est obligatoire.")
        reference = None
    elif not _reference_commande_valide(reference):
        erreurs.append("La référence doit respecter le format MR-XXXXXXXX.")
        reference = None
    else:
        reference_query = select(Commande.id).where(
            Commande.reference_commande == reference
        )
        if commande_id is not None:
            reference_query = reference_query.where(Commande.id != commande_id)
        if db.scalar(reference_query.limit(1)) is not None:
            erreurs.append("Cette référence est déjà utilisée par une autre commande.")

    intitule = intitule.strip()
    if not intitule:
        erreurs.append("L’intitulé est obligatoire.")
    elif len(intitule) > 150:
        erreurs.append("L’intitulé ne peut pas dépasser 150 caractères.")

    if service not in SERVICES_COMMANDE:
        erreurs.append("Le service sélectionné est invalide.")
    if statut not in STATUTS_COMMANDE:
        erreurs.append("Le statut sélectionné est invalide.")

    client, erreur_client = resoudre_client(
        db,
        client_lookup,
        nouveau_client_matricule,
        nouveau_client_nom,
        client_description,
        creer_client_pour_personnage,
        createur_id
    )
    if erreur_client:
        erreurs.append(erreur_client)
    elif client is None:
        erreurs.append("Un Client est obligatoire. Sélectionnez-en un ou créez son profil.")

    date_demande_value, erreur_date_demande = _parser_date_heure(
        date_demande,
        "La date de la demande",
        obligatoire=True
    )
    if erreur_date_demande:
        erreurs.append(erreur_date_demande)

    mission = None
    mission_id = mission_id.strip()
    if mission_id:
        try:
            identifiant_mission = int(mission_id)
        except ValueError:
            erreurs.append("La mission sélectionnée est invalide.")
        else:
            mission = db.scalar(
                select(Mission)
                .join(TypeMission, Mission.type_mission_id == TypeMission.id)
                .where(
                    Mission.id == identifiant_mission,
                    TypeMission.code == "livraison"
                )
            )
            if mission is None:
                erreurs.append(
                    "La mission sélectionnée est introuvable ou n’est pas de type Livraison."
                )

    nom_article = nom_article.strip() or None
    if nom_article is not None and len(nom_article) > 200:
        erreurs.append("Le nom de l’article ne peut pas dépasser 200 caractères.")

    montant = None
    if montant_article.strip():
        try:
            montant = int(montant_article.strip())
        except ValueError:
            erreurs.append("Le montant de l’article doit être un nombre entier.")
        else:
            if montant < 0:
                erreurs.append("Le montant de l’article ne peut pas être négatif.")

    frais_course_base_value = None
    if frais_course_base.strip():
        try:
            frais_course_base_value = int(frais_course_base.strip())
        except ValueError:
            erreurs.append("Les frais de course de base doivent être un nombre entier.")
        else:
            if frais_course_base_value < 0:
                erreurs.append("Les frais de course de base ne peuvent pas être négatifs.")

    frais_distance_value = None
    if frais_distance.strip():
        try:
            frais_distance_value = int(frais_distance.strip())
        except ValueError:
            erreurs.append("Les frais de distance doivent être un nombre entier.")
        else:
            if frais_distance_value < 0:
                erreurs.append("Les frais de distance ne peuvent pas être négatifs.")

    frais = None
    if frais_livraison.strip():
        try:
            frais = int(frais_livraison.strip())
        except ValueError:
            erreurs.append("Les frais de livraison doivent être un nombre entier.")
        else:
            if frais < 0:
                erreurs.append("Les frais de livraison ne peuvent pas être négatifs.")

    carte = None
    x = None
    y = None
    if service != "pret":
        rendezvous_valeurs = (
            carte_id.strip(),
            coord_x.strip(),
            coord_y.strip()
        )
        if any(rendezvous_valeurs):
            if not all(rendezvous_valeurs):
                erreurs.append(
                    "Pour définir un point de rendez-vous, indiquez la carte et les coordonnées X et Y."
                )
            else:
                try:
                    identifiant_carte = int(rendezvous_valeurs[0])
                    x = int(rendezvous_valeurs[1])
                    y = int(rendezvous_valeurs[2])
                except ValueError:
                    erreurs.append("La carte et les coordonnées du rendez-vous sont invalides.")
                    x = None
                    y = None
                else:
                    carte = db.get(Carte, identifiant_carte)
                    if carte is None:
                        erreurs.append("La carte sélectionnée est introuvable.")
                    elif not 0 <= x < carte.largeur or not 0 <= y < carte.hauteur:
                        erreurs.append(
                            "Les coordonnées du rendez-vous sont hors des limites de la carte."
                        )

    mot_client = mot_client.strip() or None
    coursier, erreur_coursier = _resoudre_coursier(db, coursier_lookup)
    if erreur_coursier:
        erreurs.append(erreur_coursier)

    date_charge, erreur_date_charge = _parser_date_heure(
        date_prise_en_charge,
        "La date de prise en charge"
    )
    if erreur_date_charge:
        erreurs.append(erreur_date_charge)

    date_cloture_value, erreur_date_cloture = _parser_date_heure(
        date_cloture,
        "La date de clôture"
    )
    if erreur_date_cloture:
        erreurs.append(erreur_date_cloture)

    delai_estime = delai_estime.strip() or None

    nombre_cases_value = None
    if nombre_cases.strip():
        try:
            nombre_cases_value = int(nombre_cases.strip())
        except ValueError:
            erreurs.append("Le nombre de cases doit être un nombre entier.")
        else:
            if nombre_cases_value < 0:
                erreurs.append("Le nombre de cases ne peut pas être négatif.")

    pm_estimes_value = None
    if pm_estimes.strip():
        try:
            pm_estimes_value = Decimal(pm_estimes.strip())
        except InvalidOperation:
            erreurs.append("Le nombre de PM estimés doit être numérique.")
        else:
            representation_pm = pm_estimes_value.as_tuple()
            if not pm_estimes_value.is_finite() or pm_estimes_value < 0:
                erreurs.append("Le nombre de PM estimés doit être positif ou nul.")
            elif pm_estimes_value >= Decimal("100000000"):
                erreurs.append("Le nombre de PM estimés dépasse la valeur maximale autorisée.")
            elif (
                representation_pm.exponent < -2
                and any(
                    chiffre != 0
                    for chiffre in representation_pm.digits[
                        representation_pm.exponent + 2:
                    ]
                )
            ):
                erreurs.append("Le nombre de PM estimés ne peut pas dépasser deux décimales.")

    return DonneesCommande(
        numero_commande=numero,
        reference_commande=reference,
        intitule=intitule,
        service=service,
        statut=statut,
        client=client,
        date_demande=date_demande_value,
        mission=mission,
        nom_article=nom_article,
        montant_article=montant,
        frais_course_base=frais_course_base_value,
        frais_distance=frais_distance_value,
        frais_livraison=frais,
        carte=carte,
        coord_x=x,
        coord_y=y,
        mot_client=mot_client,
        coursier=coursier,
        date_prise_en_charge=date_charge,
        date_cloture=date_cloture_value,
        nombre_cases=nombre_cases_value,
        delai_estime=delai_estime,
        pm_estimes=pm_estimes_value,
        erreur=erreurs[0] if erreurs else None
    )


def _formulaire_apres_erreur(
    request: Request,
    utilisateur: Utilisateur,
    db: Session,
    mode: str,
    commande_id: int | None,
    numero_commande: str,
    reference_commande: str,
    intitule: str,
    service: str,
    statut: str,
    client_lookup: str,
    nouveau_client_matricule: str,
    nouveau_client_nom: str,
    client_description: str,
    creer_client_pour_personnage: bool,
    date_demande: str,
    mission_id: str,
    nom_article: str,
    montant_article: str,
    frais_course_base: str,
    frais_distance: str,
    frais_livraison: str,
    carte_id: str,
    coord_x: str,
    coord_y: str,
    mot_client: str,
    coursier_lookup: str,
    date_prise_en_charge: str,
    date_cloture: str,
    nombre_cases: str,
    delai_estime: str,
    pm_estimes: str,
    erreur: str,
    status_code: int
):
    return _rendre_formulaire_commande(
        request,
        utilisateur,
        db,
        mode=mode,
        numero_commande=numero_commande,
        reference_commande=reference_commande,
        intitule=intitule,
        service=service,
        statut=statut,
        client_lookup=client_lookup,
        nouveau_client_matricule=nouveau_client_matricule,
        nouveau_client_nom=nouveau_client_nom,
        client_description=client_description,
        creer_client_pour_personnage=creer_client_pour_personnage,
        date_demande=date_demande,
        mission_id=mission_id,
        nom_article=nom_article,
        montant_article=montant_article,
        frais_course_base=frais_course_base,
        frais_distance=frais_distance,
        frais_livraison=frais_livraison,
        carte_id=carte_id,
        coord_x=coord_x,
        coord_y=coord_y,
        mot_client=mot_client,
        coursier_lookup=coursier_lookup,
        date_prise_en_charge=date_prise_en_charge,
        date_cloture=date_cloture,
        nombre_cases=nombre_cases,
        delai_estime=delai_estime,
        pm_estimes=pm_estimes,
        commande_id=commande_id,
        erreur=erreur,
        status_code=status_code
    )


STATUTS_COMMANDE_TERMINEES = ("refusee", "terminee", "perdue")
NOMBRE_COMMANDES_PAR_PAGE = 8


def _charger_page_commandes(
    db: Session,
    conditions: list,
    statuts: tuple[str, ...],
    page: int
) -> tuple[list[Commande], int, int]:
    conditions_liste = [*conditions, Commande.statut.in_(statuts)]
    total = db.scalar(
        select(func.count(Commande.id)).where(*conditions_liste)
    ) or 0
    nombre_pages = max(
        1,
        (total + NOMBRE_COMMANDES_PAR_PAGE - 1) // NOMBRE_COMMANDES_PAR_PAGE
    )
    page = min(page, nombre_pages)
    commandes = db.scalars(
        select(Commande)
        .options(
            selectinload(Commande.client).selectinload(Client.personnage),
            selectinload(Commande.mission),
            selectinload(Commande.carte),
            selectinload(Commande.coursier).selectinload(Coursier.personnage)
        )
        .where(*conditions_liste)
        .order_by(Commande.date_demande.desc(), Commande.id.desc())
        .offset((page - 1) * NOMBRE_COMMANDES_PAR_PAGE)
        .limit(NOMBRE_COMMANDES_PAR_PAGE)
    ).all()
    return commandes, total, page


def _url_page_commandes(
    page_a_traiter: int,
    page_terminees: int,
    filtres: dict[str, str | int]
) -> str:
    return "/commandes?" + urlencode({
        **filtres,
        "page_a_traiter": page_a_traiter,
        "page_terminees": page_terminees
    })


def _contexte_pagination_commandes(
    total: int,
    page: int,
    page_a_traiter: int,
    page_terminees: int,
    filtres: dict[str, str | int],
    nom_page: str
) -> dict:
    nombre_pages = max(
        1,
        (total + NOMBRE_COMMANDES_PAR_PAGE - 1) // NOMBRE_COMMANDES_PAR_PAGE
    )
    page_precedente = page - 1
    page_suivante = page + 1
    return {
        "page": page,
        "nombre_pages": nombre_pages,
        "total": total,
        "precedent": (
            _url_page_commandes(
                page_precedente if nom_page == "page_a_traiter" else page_a_traiter,
                page_terminees if nom_page == "page_a_traiter" else page_precedente,
                filtres
            )
            if page > 1 else None
        ),
        "suivant": (
            _url_page_commandes(
                page_suivante if nom_page == "page_a_traiter" else page_a_traiter,
                page_terminees if nom_page == "page_a_traiter" else page_suivante,
                filtres
            )
            if page < nombre_pages else None
        )
    }


def _parser_identifiant_filtre(
    valeur: str | None,
    nom_filtre: str
) -> int | None:
    if valeur is None or not valeur.strip():
        return None
    try:
        return int(valeur)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Le filtre {nom_filtre} doit être un identifiant valide."
        ) from None


@router.get("/commandes")
def liste_commandes(
    request: Request,
    statut: str = "",
    client_id: str | None = None,
    coursier_id: str | None = None,
    mission_id: str | None = None,
    page_a_traiter: int = 1,
    page_terminees: int = 1,
    utilisateur: Utilisateur = Depends(exiger_acces_commandes),
    db: Session = Depends(get_db)
):
    client_id = _parser_identifiant_filtre(client_id, "client")
    coursier_id = _parser_identifiant_filtre(coursier_id, "coursier")
    mission_id = _parser_identifiant_filtre(mission_id, "mission")

    conditions = []
    if statut:
        conditions.append(Commande.statut == statut)
    if client_id is not None:
        conditions.append(Commande.client_id == client_id)
    if coursier_id is not None:
        conditions.append(Commande.coursier_id == coursier_id)
    if mission_id is not None:
        conditions.append(Commande.mission_id == mission_id)

    page_a_traiter = max(1, page_a_traiter)
    page_terminees = max(1, page_terminees)
    filtres = {
        nom: valeur
        for nom, valeur in (
            ("statut", statut),
            ("client_id", client_id),
            ("coursier_id", coursier_id),
            ("mission_id", mission_id)
        )
        if valeur is not None and valeur != ""
    }
    commandes_a_traiter, total_a_traiter, page_a_traiter = (
        _charger_page_commandes(
            db,
            conditions,
            tuple(
                statut_code
                for statut_code in STATUTS_COMMANDE
                if statut_code not in STATUTS_COMMANDE_TERMINEES
            ),
            page_a_traiter
        )
    )
    commandes_terminees, total_terminees, page_terminees = (
        _charger_page_commandes(
            db,
            conditions,
            STATUTS_COMMANDE_TERMINEES,
            page_terminees
        )
    )
    clients_filtres = sorted(
        {
            client.id: client
            for client in db.scalars(
                select(Client)
                .join(Commande, Commande.client_id == Client.id)
                .options(selectinload(Client.personnage))
                .distinct()
            ).all()
        }.values(),
        key=lambda client: (
            client.personnage.nom.casefold(),
            client.personnage.matricule
        )
    )
    coursiers_filtres = sorted(
        {
            coursier.id: coursier
            for coursier in db.scalars(
                select(Coursier)
                .join(Commande, Commande.coursier_id == Coursier.id)
                .options(selectinload(Coursier.personnage))
                .distinct()
            ).all()
        }.values(),
        key=lambda coursier: (
            coursier.personnage.nom.casefold(),
            coursier.personnage.matricule
        )
    )
    missions_filtres = sorted(
        {
            mission.id: mission
            for mission in db.scalars(
                select(Mission)
                .join(Commande, Commande.mission_id == Mission.id)
                .distinct()
            ).all()
        }.values(),
        key=lambda mission: (mission.titre.casefold(), mission.id)
    )
    return templates.TemplateResponse(
        request=request,
        name="commandes.html",
        context={
            "utilisateur": utilisateur,
            **_contexte_navigation(utilisateur, db),
            "commandes_a_traiter": commandes_a_traiter,
            "commandes_terminees": commandes_terminees,
            "pagination_a_traiter": _contexte_pagination_commandes(
                total_a_traiter,
                page_a_traiter,
                page_a_traiter,
                page_terminees,
                filtres,
                "page_a_traiter"
            ),
            "pagination_terminees": _contexte_pagination_commandes(
                total_terminees,
                page_terminees,
                page_a_traiter,
                page_terminees,
                filtres,
                "page_terminees"
            ),
            "filtres": {
                "statut": statut,
                "client_id": client_id,
                "coursier_id": coursier_id,
                "mission_id": mission_id
            },
            "services_commande": SERVICES_COMMANDE,
            "statuts_commande": STATUTS_COMMANDE,
            "clients_filtres": clients_filtres,
            "coursiers_filtres": coursiers_filtres,
            "missions_filtres": missions_filtres,
            "peut_gerer_commandes": utilisateur.role == "admin"
        }
    )


@router.get("/commandes/nouveau")
def formulaire_nouvelle_commande(
    request: Request,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    return _rendre_formulaire_commande(
        request,
        administrateur,
        db,
        mode="creation"
    )


@router.get("/commandes/{commande_id}")
def fiche_commande(
    request: Request,
    commande_id: int,
    utilisateur: Utilisateur = Depends(exiger_acces_commandes),
    db: Session = Depends(get_db)
):
    commande = _charger_commande(db, commande_id)
    return templates.TemplateResponse(
        request=request,
        name="commande_detail.html",
        context={
            "utilisateur": utilisateur,
            **_contexte_navigation(utilisateur, db),
            "commande": commande,
            "services_commande": SERVICES_COMMANDE,
            "statuts_commande": STATUTS_COMMANDE,
            "peut_generer_message_client": _commande_peut_generer_message_client(
                commande.statut
            ),
            "peut_gerer_commandes": utilisateur.role == "admin"
        }
    )


@router.post("/commandes")
def creer_commande(
    request: Request,
    numero_commande: str = Form(...),
    reference_commande: str = Form(""),
    intitule: str = Form(...),
    service: str = Form(...),
    statut: str = Form(...),
    client_lookup: str = Form(""),
    nouveau_client_matricule: str = Form(""),
    nouveau_client_nom: str = Form(""),
    client_description: str = Form(""),
    creer_client_pour_personnage: bool = Form(False),
    date_demande: str = Form(...),
    mission_id: str = Form(""),
    nom_article: str = Form(""),
    montant_article: str = Form(""),
    frais_course_base: str = Form(""),
    frais_distance: str = Form(""),
    frais_livraison: str = Form(""),
    carte_id: str = Form(""),
    coord_x: str = Form(""),
    coord_y: str = Form(""),
    mot_client: str = Form(""),
    coursier_lookup: str = Form(""),
    date_prise_en_charge: str = Form(""),
    date_cloture: str = Form(""),
    nombre_cases: str = Form(""),
    delai_estime: str = Form(""),
    pm_estimes: str = Form(""),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    donnees = _valider_formulaire_commande(
        db,
        numero_commande,
        reference_commande,
        None,
        intitule,
        service,
        statut,
        client_lookup,
        nouveau_client_matricule,
        nouveau_client_nom,
        client_description,
        creer_client_pour_personnage,
        administrateur.id,
        date_demande,
        mission_id,
        nom_article,
        montant_article,
        frais_course_base,
        frais_distance,
        frais_livraison,
        carte_id,
        coord_x,
        coord_y,
        mot_client,
        coursier_lookup,
        date_prise_en_charge,
        date_cloture,
        nombre_cases,
        delai_estime,
        pm_estimes
    )
    if donnees.erreur:
        return _formulaire_apres_erreur(
            request, administrateur, db, "creation", None,
            numero_commande, reference_commande, intitule, service, statut, client_lookup,
            nouveau_client_matricule, nouveau_client_nom, client_description,
            creer_client_pour_personnage,
            date_demande, mission_id, nom_article, montant_article, frais_course_base,
            frais_distance, frais_livraison, carte_id,
            coord_x, coord_y, mot_client, coursier_lookup,
            date_prise_en_charge, date_cloture, nombre_cases, delai_estime,
            pm_estimes,
            donnees.erreur, 400
        )

    reference_auto_generee = donnees.reference_commande is None
    commande = Commande(
        reference_commande=(
            _generer_reference_unique(db)
            if reference_auto_generee
            else donnees.reference_commande
        ),
        numero_commande=donnees.numero_commande,
        intitule=donnees.intitule,
        service=donnees.service,
        statut=donnees.statut,
        client=donnees.client,
        date_demande=donnees.date_demande,
        mission=donnees.mission,
        nom_article=donnees.nom_article,
        montant_article=donnees.montant_article,
        frais_course_base=donnees.frais_course_base,
        frais_distance=donnees.frais_distance,
        frais_livraison=donnees.frais_livraison,
        carte=donnees.carte,
        coord_x=donnees.coord_x,
        coord_y=donnees.coord_y,
        mot_client=donnees.mot_client,
        coursier=donnees.coursier,
        date_prise_en_charge=donnees.date_prise_en_charge,
        date_cloture=donnees.date_cloture,
        nombre_cases=donnees.nombre_cases,
        delai_estime=donnees.delai_estime,
        pm_estimes=donnees.pm_estimes
    )
    db.add(commande)
    if donnees.mission is not None:
        trajet = donnees.mission.trajet
        if trajet is not None:
            db.flush()
            for etape in trajet.etapes:
                etape.commandes.append(commande)
    for tentative in range(3):
        try:
            db.commit()
            break
        except IntegrityError as exc:
            db.rollback()
            if (
                reference_auto_generee
                and _est_collision_reference_commande(exc)
                and tentative < 2
            ):
                commande.reference_commande = _generer_reference_unique(db)
                db.add(commande)
                continue
            erreur = (
                "La référence générée est déjà utilisée. Réessayez."
                if reference_auto_generee and _est_collision_reference_commande(exc)
                else (
                    "Cette référence est déjà utilisée."
                    if _est_collision_reference_commande(exc)
                    else "Le numéro de commande existe déjà ou une référence n’est plus valide."
                )
            )
            return _formulaire_apres_erreur(
                request, administrateur, db, "creation", None,
                numero_commande, reference_commande, intitule, service, statut, client_lookup,
                nouveau_client_matricule, nouveau_client_nom, client_description,
                creer_client_pour_personnage,
                date_demande, mission_id, nom_article, montant_article, frais_course_base,
                frais_distance, frais_livraison, carte_id,
                coord_x, coord_y, mot_client, coursier_lookup,
                date_prise_en_charge, date_cloture, nombre_cases, delai_estime,
                pm_estimes,
                erreur,
                409
            )
    return RedirectResponse(url="/commandes", status_code=303)


@router.get("/commandes/{commande_id}/modifier")
def formulaire_modifier_commande(
    request: Request,
    commande_id: int,
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    commande = _charger_commande(db, commande_id)
    return _rendre_formulaire_commande(
        request,
        administrateur,
        db,
        mode="modification",
        numero_commande=str(commande.numero_commande),
        reference_commande=commande.reference_commande,
        intitule=commande.intitule,
        service=commande.service,
        statut=commande.statut,
        client_lookup=commande.client.personnage.matricule,
        date_demande=commande.date_demande.astimezone().strftime("%Y-%m-%dT%H:%M"),
        mission_id=str(commande.mission_id or ""),
        nom_article=commande.nom_article or "",
        montant_article=(
            str(commande.montant_article)
            if commande.montant_article is not None
            else ""
        ),
        frais_course_base=(
            str(commande.frais_course_base)
            if commande.frais_course_base is not None
            else ""
        ),
        frais_distance=(
            str(commande.frais_distance)
            if commande.frais_distance is not None
            else ""
        ),
        frais_livraison=(
            str(commande.frais_livraison)
            if commande.frais_livraison is not None
            else ""
        ),
        carte_id=str(commande.carte_id or ""),
        coord_x=str(commande.coord_x) if commande.coord_x is not None else "",
        coord_y=str(commande.coord_y) if commande.coord_y is not None else "",
        mot_client=commande.mot_client or "",
        coursier_lookup=(
            commande.coursier.personnage.matricule
            if commande.coursier is not None
            else ""
        ),
        date_prise_en_charge=(
            commande.date_prise_en_charge.astimezone().strftime("%Y-%m-%dT%H:%M")
            if commande.date_prise_en_charge is not None
            else ""
        ),
        date_cloture=(
            commande.date_cloture.astimezone().strftime("%Y-%m-%dT%H:%M")
            if commande.date_cloture is not None
            else ""
        ),
        nombre_cases=(
            str(commande.nombre_cases)
            if commande.nombre_cases is not None
            else ""
        ),
        delai_estime=commande.delai_estime or "",
        pm_estimes=(
            str(commande.pm_estimes)
            if commande.pm_estimes is not None
            else ""
        ),
        commande_id=commande.id
    )


@router.post("/commandes/{commande_id}/modifier")
def modifier_commande(
    request: Request,
    commande_id: int,
    numero_commande: str = Form(...),
    reference_commande: str = Form(""),
    intitule: str = Form(...),
    service: str = Form(...),
    statut: str = Form(...),
    client_lookup: str = Form(""),
    nouveau_client_matricule: str = Form(""),
    nouveau_client_nom: str = Form(""),
    client_description: str = Form(""),
    creer_client_pour_personnage: bool = Form(False),
    date_demande: str = Form(...),
    mission_id: str = Form(""),
    nom_article: str = Form(""),
    montant_article: str = Form(""),
    frais_course_base: str = Form(""),
    frais_distance: str = Form(""),
    frais_livraison: str = Form(""),
    carte_id: str = Form(""),
    coord_x: str = Form(""),
    coord_y: str = Form(""),
    mot_client: str = Form(""),
    coursier_lookup: str = Form(""),
    date_prise_en_charge: str = Form(""),
    date_cloture: str = Form(""),
    nombre_cases: str = Form(""),
    delai_estime: str = Form(""),
    pm_estimes: str = Form(""),
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    commande = _charger_commande(db, commande_id)
    donnees = _valider_formulaire_commande(
        db,
        numero_commande,
        reference_commande,
        commande.id,
        intitule,
        service,
        statut,
        client_lookup,
        nouveau_client_matricule,
        nouveau_client_nom,
        client_description,
        creer_client_pour_personnage,
        administrateur.id,
        date_demande,
        mission_id,
        nom_article,
        montant_article,
        frais_course_base,
        frais_distance,
        frais_livraison,
        carte_id,
        coord_x,
        coord_y,
        mot_client,
        coursier_lookup,
        date_prise_en_charge,
        date_cloture,
        nombre_cases,
        delai_estime,
        pm_estimes
    )
    if donnees.erreur:
        return _formulaire_apres_erreur(
            request, administrateur, db, "modification", commande.id,
            numero_commande, reference_commande, intitule, service, statut, client_lookup,
            nouveau_client_matricule, nouveau_client_nom, client_description,
            creer_client_pour_personnage,
            date_demande, mission_id, nom_article, montant_article, frais_course_base,
            frais_distance, frais_livraison, carte_id,
            coord_x, coord_y, mot_client, coursier_lookup,
            date_prise_en_charge, date_cloture, nombre_cases, delai_estime,
            pm_estimes,
            donnees.erreur, 400
        )

    ancienne_mission = commande.mission
    ancien_trajet = ancienne_mission.trajet if ancienne_mission is not None else None
    if ancien_trajet is not None and ancienne_mission is not donnees.mission:
        for etape in ancien_trajet.etapes:
            if commande in etape.commandes:
                etape.commandes.remove(commande)

    commande.numero_commande = donnees.numero_commande
    commande.reference_commande = donnees.reference_commande
    commande.intitule = donnees.intitule
    commande.service = donnees.service
    commande.statut = donnees.statut
    commande.client = donnees.client
    commande.date_demande = donnees.date_demande
    commande.mission = donnees.mission
    commande.nom_article = donnees.nom_article
    commande.montant_article = donnees.montant_article
    commande.frais_course_base = donnees.frais_course_base
    commande.frais_distance = donnees.frais_distance
    commande.frais_livraison = donnees.frais_livraison
    commande.carte = donnees.carte
    commande.coord_x = donnees.coord_x
    commande.coord_y = donnees.coord_y
    commande.mot_client = donnees.mot_client
    commande.coursier = donnees.coursier
    commande.date_prise_en_charge = donnees.date_prise_en_charge
    commande.date_cloture = donnees.date_cloture
    commande.nombre_cases = donnees.nombre_cases
    commande.delai_estime = donnees.delai_estime
    commande.pm_estimes = donnees.pm_estimes
    if donnees.mission is not None and donnees.mission.trajet is not None:
        for etape in donnees.mission.trajet.etapes:
            if commande not in etape.commandes:
                etape.commandes.append(commande)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        return _formulaire_apres_erreur(
            request, administrateur, db, "modification", commande_id,
            numero_commande, reference_commande, intitule, service, statut, client_lookup,
            nouveau_client_matricule, nouveau_client_nom, client_description,
            creer_client_pour_personnage,
            date_demande, mission_id, nom_article, montant_article, frais_course_base,
            frais_distance, frais_livraison, carte_id,
            coord_x, coord_y, mot_client, coursier_lookup,
            date_prise_en_charge, date_cloture, nombre_cases, delai_estime,
            pm_estimes,
            (
                "Cette référence est déjà utilisée."
                if _est_collision_reference_commande(exc)
                else "Le numéro de commande existe déjà ou une référence n’est plus valide."
            ),
            409
        )

    return RedirectResponse(url="/commandes", status_code=303)


@router.post("/commandes/{commande_id}/supprimer")
def supprimer_commande(
    commande_id: int,
    db: Session = Depends(get_db),
    _: Utilisateur = Depends(exiger_admin)
):
    commande = db.get(Commande, commande_id)
    if commande is None:
        raise HTTPException(status_code=404, detail="Commande introuvable.")

    db.delete(commande)
    db.commit()
    return RedirectResponse(url="/commandes", status_code=303)


def _charger_commande_par_reference(
    db: Session,
    reference: str
) -> Commande | None:
    return db.scalar(
        select(Commande)
        .options(
            selectinload(Commande.client).selectinload(Client.personnage),
            selectinload(Commande.coursier).selectinload(Coursier.personnage),
            selectinload(Commande.carte),
            selectinload(Commande.mission).selectinload(Mission.trajet).selectinload(
                Trajet.carte
            ),
            selectinload(Commande.mission).selectinload(Mission.trajet).selectinload(
                Trajet.etapes
            ).selectinload(EtapeTrajet.commandes),
            selectinload(Commande.mission).selectinload(Mission.trajet).selectinload(
                Trajet.etapes
            ).selectinload(EtapeTrajet.carte),
        )
        .where(Commande.reference_commande == reference)
    )


def _lien_fiche_commande_si_accessible(
    commande: Commande | None,
    utilisateur: Utilisateur | None
) -> str | None:
    if (
        commande is None
        or utilisateur is None
        or not getattr(utilisateur, "peut_acceder_commandes", False)
    ):
        return None
    return f"/commandes/{commande.id}"


def _rendre_page_suivi(
    request: Request,
    db: Session,
    reference: str,
    status_code: int = 200,
    message_erreur: str | None = None
):
    reference = _normaliser_reference_commande(reference)
    commande = (
        _charger_commande_par_reference(db, reference)
        if _reference_commande_valide(reference)
        else None
    )
    if commande is None:
        status_code = 404

    utilisateur = obtenir_utilisateur_connecte(request, db)
    contexte_navigation = (
        _contexte_navigation(utilisateur, db)
        if utilisateur is not None
        else {
            "peut_preparer_itineraires": False,
            "peut_gerer_affectations": False,
            "peut_gerer_clients": False
        }
    )

    csrf_token = None
    if commande is not None and commande.statut == "devis_envoye":
        csrf_token = request.session.get(CSRF_SESSION_KEY)
        if not isinstance(csrf_token, str):
            csrf_token = secrets.token_urlsafe(32)
            request.session[CSRF_SESSION_KEY] = csrf_token

    lien_coursier = None
    if commande is not None and commande.coursier is not None:
        matricule = commande.coursier.personnage.matricule
        lien_coursier = (
            "https://www.angemoniaque.com/event?personnage="
            + quote(matricule, safe="")
        )

    total_a_regler = None
    if (
        commande is not None
        and commande.montant_article is not None
        and commande.frais_livraison is not None
    ):
        total_a_regler = commande.montant_article + commande.frais_livraison

    suivi_disponible = (
        commande is not None
        and commande.statut in STATUTS_SUIVI_LIVRAISON
    )
    trajet_commande = (
        getattr(getattr(commande, "mission", None), "trajet", None)
        if commande is not None
        else None
    )
    nombre_etapes_trajet = (
        len(trajet_commande.etapes)
        if trajet_commande is not None
        else None
    )
    if commande is not None and commande.statut == "en_attente":
        message_suivi_livraison = "Le suivi de livraison n'a pas encore commencé."
    elif commande is not None and commande.statut in {"refusee", "terminee", "perdue"}:
        message_suivi_livraison = "Le suivi de livraison est terminé ou indisponible."
    else:
        message_suivi_livraison = None

    confirmation = request.session.pop(
        "commande_signature_confirmation",
        None
    )
    return templates.TemplateResponse(
        request=request,
        name="commande_suivi.html",
        context={
            "afficher_logo_jeu": True,
            **contexte_navigation,
            "utilisateur": utilisateur,
            "commande": commande,
            "statuts_commande": STATUTS_COMMANDE,
            "csrf_token": csrf_token,
            "lien_fiche_commande": _lien_fiche_commande_si_accessible(
                commande,
                utilisateur
            ),
            "lien_coursier": lien_coursier,
            "total_a_regler": total_a_regler,
            "suivi_disponible": suivi_disponible,
            "nombre_etapes_trajet": nombre_etapes_trajet,
            "message_suivi_livraison": message_suivi_livraison,
            "confirmation": confirmation,
            "message_erreur": message_erreur
        },
        status_code=status_code
    )


@router.get("/suivi-commande")
def suivre_commande(
    request: Request,
    ref: str = "",
    db: Session = Depends(get_db)
):
    return _rendre_page_suivi(request, db, ref)


def _charger_donnees_suivi_livraison(
    db: Session,
    reference: str,
) -> tuple[Commande | None, str | None]:
    reference = _normaliser_reference_commande(reference)
    if not _reference_commande_valide(reference):
        return None, "Commande introuvable."
    commande = _charger_commande_par_reference(db, reference)
    if commande is None:
        return None, "Commande introuvable."
    if commande.statut not in STATUTS_SUIVI_LIVRAISON:
        if commande.statut == "en_attente":
            return commande, "Le suivi de livraison n'a pas encore commencé."
        return commande, "Le suivi de livraison est terminé ou indisponible."
    if commande.mission is None or commande.mission.trajet is None:
        return commande, (
            "Le suivi cartographique sera disponible dès que votre coursier "
            "aura préparé son itinéraire."
        )
    trajet = commande.mission.trajet
    if trajet.carte_id is None or db.get(Carte, trajet.carte_id) is None:
        return commande, "La carte associée à l’itinéraire est indisponible."
    return commande, None


@router.get("/suivi-livraison")
def suivre_livraison(
    request: Request,
    ref: str = "",
    db: Session = Depends(get_db),
):
    utilisateur = obtenir_utilisateur_connecte(request, db)
    contexte_navigation = (
        _contexte_navigation(utilisateur, db)
        if utilisateur is not None
        else {
            "peut_preparer_itineraires": False,
            "peut_gerer_affectations": False,
            "peut_gerer_clients": False,
        }
    )
    contexte_page = {
        "afficher_logo_jeu": True,
        **contexte_navigation,
        "utilisateur": utilisateur,
    }

    commande, message = _charger_donnees_suivi_livraison(db, ref)
    if commande is None:
        return templates.TemplateResponse(
            request=request,
            name="suivi_livraison.html",
            context={
                **contexte_page,
                "commande": None,
                "message_suivi": "Commande introuvable.",
                "suivi_disponible": False,
            },
            status_code=404,
        )

    return templates.TemplateResponse(
        request=request,
        name="suivi_livraison.html",
        context={
            **contexte_page,
            "commande": commande,
            "message_suivi": message,
            "suivi_disponible": message is None,
        },
        status_code=200,
    )


@router.get("/api/suivi-livraison")
def obtenir_donnees_suivi_livraison(
    request: Request,
    ref: str = "",
    db: Session = Depends(get_db),
):
    commande, message = _charger_donnees_suivi_livraison(db, ref)
    if commande is None:
        raise HTTPException(status_code=404, detail="Commande introuvable.")
    if message is not None:
        raise HTTPException(status_code=409, detail=message)

    mission = commande.mission
    if mission is None or mission.trajet is None:
        raise HTTPException(status_code=409, detail="Trajet indisponible.")
    trajet = mission.trajet
    if trajet.carte_id is None:
        raise HTTPException(
            status_code=409,
            detail="La carte associée à l’itinéraire est indisponible.",
        )

    carte = db.get(Carte, trajet.carte_id)
    if carte is None:
        raise HTTPException(
            status_code=409,
            detail="La carte associée à l’itinéraire est indisponible.",
        )
    cases = db.scalars(
        select(CaseCarte)
        .where(CaseCarte.carte_id == carte.id)
        .order_by(CaseCarte.x, CaseCarte.y)
    ).all()

    portails = db.scalars(
        select(Personnage)
        .where(
            Personnage.clan == "Portail",
            Personnage.carte_id == carte.id,
            Personnage.coord_x.is_not(None),
            Personnage.coord_y.is_not(None),
            Personnage.coord_x >= 0,
            Personnage.coord_x < carte.largeur,
            Personnage.coord_y >= 0,
            Personnage.coord_y < carte.hauteur,
        )
    ).all()

    utilisateur = obtenir_utilisateur_connecte(request, db)
    peut_voir_fiches_personnages = (
        utilisateur is not None and utilisateur.role == "admin"
    )
    personnages = []
    if commande.coursier is not None:
        coursier = commande.coursier.personnage
        if (
            coursier is not None
            and coursier.carte_id == carte.id
            and coursier.coord_x is not None
            and coursier.coord_y is not None
            and 0 <= coursier.coord_x < carte.largeur
            and 0 <= coursier.coord_y < carte.hauteur
        ):
            donnees_coursier = {
                "nom": coursier.nom,
                "matricule": coursier.matricule,
                "x": coursier.coord_x,
                "y": coursier.coord_y,
                "clan": coursier.clan,
                "niveau": coursier.niveau,
                "faction": coursier.faction,
                "image_url": coursier.image_url,
                "famille": {
                    "Humains": "Soldats",
                    "Démons": "Démons",
                    "Anges": "Anges",
                    "Parias": "Parias",
                }.get(coursier.clan),
            }
            if peut_voir_fiches_personnages:
                donnees_coursier["id"] = coursier.id
            personnages.append(donnees_coursier)

    for portail in portails:
        donnees_portail = {
            "nom": portail.nom,
            "matricule": "",
            "x": portail.coord_x,
            "y": portail.coord_y,
            "clan": "Portail",
            "niveau": portail.niveau,
            "faction": portail.faction,
            "image_url": portail.image_url,
            "famille": None,
        }
        if peut_voir_fiches_personnages:
            donnees_portail["id"] = portail.id
        personnages.append(donnees_portail)

    etapes_associees = []
    for etape in sorted(trajet.etapes, key=lambda item: item.position):
        if any(item.id == commande.id for item in etape.commandes):
            etapes_associees.append({
                "position": etape.position,
                "x": etape.x,
                "y": etape.y,
                "carte_id": etape.carte_id,
                "commentaire": etape.commentaire,
            })

    return {
        "carte": {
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
        },
        "personnages": personnages,
        "etapes": etapes_associees,
    }


@router.post("/suivi-commande/signature")
def accepter_devis_commande(
    request: Request,
    reference_commande: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db)
):
    expected_token = request.session.get(CSRF_SESSION_KEY)
    if (
        not isinstance(expected_token, str)
        or not secrets.compare_digest(csrf_token, expected_token)
    ):
        return _rendre_page_suivi(
            request,
            db,
            reference_commande,
            status_code=403,
            message_erreur=(
                "Le formulaire a expiré. Vérifiez le suivi de votre commande "
                "puis réessayez."
            )
        )

    reference = _normaliser_reference_commande(reference_commande)
    if not _reference_commande_valide(reference):
        return _rendre_page_suivi(request, db, reference, status_code=404)

    resultat = db.execute(
        update(Commande)
        .where(
            Commande.reference_commande == reference,
            Commande.statut == "devis_envoye"
        )
        .values(
            statut="devis_signe",
            date_signature_devis=datetime.now(timezone.utc)
        )
    )
    if resultat.rowcount == 1:
        db.commit()
        request.session["commande_signature_confirmation"] = (
            "Votre devis a bien été accepté."
        )
        return RedirectResponse(
            url=f"/suivi-commande?ref={reference}",
            status_code=303
        )

    db.rollback()
    return _rendre_page_suivi(
        request,
        db,
        reference,
        status_code=409,
        message_erreur=(
            "Ce devis ne peut plus être signé : son statut a changé ou il a "
            "déjà été accepté."
        )
    )

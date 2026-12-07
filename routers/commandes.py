from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.models import (
    Carte,
    Client,
    Commande,
    Coursier,
    Mission,
    Personnage,
    TypeMission,
    Utilisateur
)
from dependencies.auth import (
    exiger_acces_commandes,
    exiger_admin,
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
    "confiee": "Confié",
    "refusee": "Refusée",
    "terminee": "Terminée",
    "perdue": "Perdue"
}


@dataclass
class DonneesCommande:
    numero_commande: int | None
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
    erreur: str | None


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
    date_cloture: str
) -> DonneesCommande:
    erreurs: list[str] = []

    try:
        numero = int(numero_commande.strip())
    except ValueError:
        numero = None
        erreurs.append("Le numéro de commande doit être un nombre entier.")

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

    return DonneesCommande(
        numero_commande=numero,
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
        erreur=erreurs[0] if erreurs else None
    )


def _formulaire_apres_erreur(
    request: Request,
    utilisateur: Utilisateur,
    db: Session,
    mode: str,
    commande_id: int | None,
    numero_commande: str,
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
    erreur: str,
    status_code: int
):
    return _rendre_formulaire_commande(
        request,
        utilisateur,
        db,
        mode=mode,
        numero_commande=numero_commande,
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
        commande_id=commande_id,
        erreur=erreur,
        status_code=status_code
    )


def _charger_liste_commandes(db: Session) -> list[Commande]:
    return db.scalars(
        select(Commande)
        .options(
            selectinload(Commande.client).selectinload(Client.personnage),
            selectinload(Commande.mission),
            selectinload(Commande.carte),
            selectinload(Commande.coursier).selectinload(Coursier.personnage)
        )
        .order_by(Commande.date_demande.desc(), Commande.id.desc())
    ).all()


@router.get("/commandes")
def liste_commandes(
    request: Request,
    utilisateur: Utilisateur = Depends(exiger_acces_commandes),
    db: Session = Depends(get_db)
):
    commandes = _charger_liste_commandes(db)
    clients_filtres = sorted(
        {commande.client.id: commande.client for commande in commandes}.values(),
        key=lambda client: (
            client.personnage.nom.casefold(),
            client.personnage.matricule
        )
    )
    coursiers_filtres = sorted(
        {
            commande.coursier.id: commande.coursier
            for commande in commandes
            if commande.coursier is not None
        }.values(),
        key=lambda coursier: (
            coursier.personnage.nom.casefold(),
            coursier.personnage.matricule
        )
    )
    missions_filtres = sorted(
        {
            commande.mission.id: commande.mission
            for commande in commandes
            if commande.mission is not None
        }.values(),
        key=lambda mission: (mission.titre.casefold(), mission.id)
    )
    return templates.TemplateResponse(
        request=request,
        name="commandes.html",
        context={
            "utilisateur": utilisateur,
            **_contexte_navigation(utilisateur, db),
            "commandes": commandes,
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
            "peut_gerer_commandes": utilisateur.role == "admin"
        }
    )


@router.post("/commandes")
def creer_commande(
    request: Request,
    numero_commande: str = Form(...),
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
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    donnees = _valider_formulaire_commande(
        db,
        numero_commande,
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
        date_cloture
    )
    if donnees.erreur:
        return _formulaire_apres_erreur(
            request, administrateur, db, "creation", None,
            numero_commande, intitule, service, statut, client_lookup,
            nouveau_client_matricule, nouveau_client_nom, client_description,
            creer_client_pour_personnage,
            date_demande, mission_id, nom_article, montant_article, frais_course_base,
            frais_distance, frais_livraison, carte_id,
            coord_x, coord_y, mot_client, coursier_lookup,
            date_prise_en_charge, date_cloture, donnees.erreur, 400
        )

    commande = Commande(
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
        date_cloture=donnees.date_cloture
    )
    db.add(commande)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _formulaire_apres_erreur(
            request, administrateur, db, "creation", None,
            numero_commande, intitule, service, statut, client_lookup,
            nouveau_client_matricule, nouveau_client_nom, client_description,
            creer_client_pour_personnage,
            date_demande, mission_id, nom_article, montant_article, frais_course_base,
            frais_distance, frais_livraison, carte_id,
            coord_x, coord_y, mot_client, coursier_lookup,
            date_prise_en_charge, date_cloture,
            "Le numéro de commande existe déjà ou une référence n’est plus valide.",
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
        commande_id=commande.id
    )


@router.post("/commandes/{commande_id}/modifier")
def modifier_commande(
    request: Request,
    commande_id: int,
    numero_commande: str = Form(...),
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
    administrateur: Utilisateur = Depends(exiger_admin),
    db: Session = Depends(get_db)
):
    commande = _charger_commande(db, commande_id)
    donnees = _valider_formulaire_commande(
        db,
        numero_commande,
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
        date_cloture
    )
    if donnees.erreur:
        return _formulaire_apres_erreur(
            request, administrateur, db, "modification", commande.id,
            numero_commande, intitule, service, statut, client_lookup,
            nouveau_client_matricule, nouveau_client_nom, client_description,
            creer_client_pour_personnage,
            date_demande, mission_id, nom_article, montant_article, frais_course_base,
            frais_distance, frais_livraison, carte_id,
            coord_x, coord_y, mot_client, coursier_lookup,
            date_prise_en_charge, date_cloture, donnees.erreur, 400
        )

    commande.numero_commande = donnees.numero_commande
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
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _formulaire_apres_erreur(
            request, administrateur, db, "modification", commande_id,
            numero_commande, intitule, service, statut, client_lookup,
            nouveau_client_matricule, nouveau_client_nom, client_description,
            creer_client_pour_personnage,
            date_demande, mission_id, nom_article, montant_article, frais_course_base,
            frais_distance, frais_livraison, carte_id,
            coord_x, coord_y, mot_client, coursier_lookup,
            date_prise_en_charge, date_cloture,
            "Le numéro de commande existe déjà ou une référence n’est plus valide.",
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

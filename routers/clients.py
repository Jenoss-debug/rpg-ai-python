from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from database.connexion import get_db
from database.models import (
    Client,
    Commande,
    Coursier,
    Delit,
    Mission,
    Personnage,
    Utilisateur
)
from dependencies.auth import exiger_acces_clients
from routers.personnage_sort import cle_tri_matricule
from routers.templates import templates


router = APIRouter()
STATUTS_COMMANDE_CLIENT = (
    "devis_signe",
    "confiee",
    "terminee",
    "perdue",
)


def _charger_client(db: Session, client_id: int) -> Client | None:
    return db.scalar(
        select(Client)
        .options(
            selectinload(Client.personnage).selectinload(Personnage.compte),
            selectinload(Client.personnage)
            .selectinload(Personnage.coursier)
            .selectinload(Coursier.grade)
        )
        .where(Client.id == client_id)
    )


def resoudre_client(
    db: Session,
    recherche: str,
    nouveau_matricule: str,
    nouveau_nom: str,
    description: str,
    creer_profil_personnage: bool,
    createur_id: int
) -> tuple[Client | None, str | None]:
    recherche = recherche.strip()
    nouveau_matricule = nouveau_matricule.strip()
    nouveau_nom = nouveau_nom.strip()
    description = description.strip()

    personnage = None
    if recherche:
        valeur = recherche.lower()
        personnages = db.scalars(
            select(Personnage)
            .options(selectinload(Personnage.client))
            .where(
                or_(
                    func.lower(Personnage.matricule) == valeur,
                    func.lower(Personnage.nom) == valeur
                )
            )
        ).all()
        if len(personnages) > 1:
            return None, (
                "Plusieurs personnages correspondent à cette recherche. "
                "Utilisez leur matricule pour les distinguer."
            )
        if personnages:
            personnage = personnages[0]
            if personnage.client is not None:
                return personnage.client, None
            if not creer_profil_personnage:
                return None, (
                    "Ce personnage n’a pas encore de profil Client. "
                    "Confirmez sa création en cochant la case correspondante."
                )

    if personnage is not None:
        return Client(
            personnage_id=personnage.id,
            description=description or None
        ), None

    if not nouveau_matricule and not nouveau_nom:
        if recherche:
            return None, (
                "Aucun personnage ne correspond. Pour créer une nouvelle "
                "identité, renseignez son nom et son matricule."
            )
        return None, None
    if not nouveau_matricule or not nouveau_nom:
        return None, (
            "Pour créer un nouveau personnage, le nom et le matricule "
            "sont obligatoires."
        )
    if len(nouveau_matricule) > 50:
        return None, "Le matricule du client ne peut pas dépasser 50 caractères."
    if len(nouveau_nom) > 100:
        return None, "Le nom du personnage ne peut pas dépasser 100 caractères."

    personnages = db.scalars(
        select(Personnage)
        .options(selectinload(Personnage.client))
        .where(func.lower(Personnage.matricule) == nouveau_matricule.lower())
    ).all()
    if len(personnages) > 1:
        return None, (
            "Plusieurs personnages correspondent à ce matricule. "
            "Vérifiez les données avant de créer le client."
        )
    if personnages:
        personnage = personnages[0]
        if personnage.client is not None:
            return personnage.client, None
        if not creer_profil_personnage:
            return None, (
                "Ce matricule appartient déjà à un personnage sans profil "
                "Client. Confirmez sa création en cochant la case correspondante."
            )
    else:
        personnage = Personnage(
            matricule=nouveau_matricule,
            nom=nouveau_nom,
            utilisateur_id=None,
            cree_par_utilisateur_id=createur_id
        )

    if personnage.id is not None:
        return Client(
            personnage_id=personnage.id,
            description=description or None
        ), None
    return Client(
        personnage=personnage,
        description=description or None
    ), None


def _rendre_formulaire_client(
    request: Request,
    utilisateur: Utilisateur,
    mode: str,
    matricule: str = "",
    nom: str = "",
    description: str = "",
    client_id: int | None = None,
    erreur: str | None = None,
    status_code: int = 200
):
    return templates.TemplateResponse(
        request=request,
        name="client_form.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "mode": mode,
            "matricule": matricule,
            "nom": nom,
            "description": description,
            "client_id": client_id,
            "erreur": erreur
        },
        status_code=status_code
    )


@router.get("/clients")
def liste_clients(
    request: Request,
    q: str = "",
    page_clients: int = 1,
    page_prospects: int = 1,
    utilisateur: Utilisateur = Depends(exiger_acces_clients),
    db: Session = Depends(get_db)
):
    recherche = q.strip()
    requete = (
        select(
            Client.id,
            Personnage.matricule,
            func.count(Commande.id).label("nombre_commandes"),
            func.count(
                case(
                    (
                        Commande.statut.in_(STATUTS_COMMANDE_CLIENT),
                        Commande.id,
                    )
                )
            ).label("nombre_commandes_qualifiantes"),
        )
        .join(Personnage, Client.personnage_id == Personnage.id)
        .outerjoin(Commande, Commande.client_id == Client.id)
        .group_by(Client.id, Personnage.matricule)
    )
    if recherche:
        motif = f"%{recherche}%"
        requete = requete.where(
            or_(
                Personnage.nom.ilike(motif),
                Personnage.matricule.ilike(motif)
            )
        )

    clients: list[tuple[int, str, int, int]] = []
    prospects: list[tuple[int, str, int, int]] = []
    nombre_commandes: dict[int, int] = {}
    for client_id, matricule, nombre, commandes_qualifiantes in db.execute(
        requete
    ).all():
        client = (client_id, matricule, nombre, commandes_qualifiantes)
        nombre_commandes[client_id] = nombre
        if commandes_qualifiantes:
            clients.append(client)
        else:
            prospects.append(client)

    def cle_tri_client(
        client: tuple[int, str, int, int]
    ) -> tuple[int, int, str, int]:
        return cle_tri_matricule(client[0], client[1])

    clients.sort(key=cle_tri_client)
    prospects.sort(key=cle_tri_client)
    total_clients = len(clients)
    total_prospects = len(prospects)

    nombre_par_page = 20
    nombre_pages_clients = max(
        1, (total_clients + nombre_par_page - 1) // nombre_par_page
    )
    nombre_pages_prospects = max(
        1, (total_prospects + nombre_par_page - 1) // nombre_par_page
    )
    page_clients = min(max(page_clients, 1), nombre_pages_clients)
    page_prospects = min(max(page_prospects, 1), nombre_pages_prospects)

    def page_courante(
        entrees: list[tuple[int, str, int, int]], page: int
    ) -> list[int]:
        debut = (page - 1) * nombre_par_page
        return [
            client_id
            for client_id, _, _, _ in entrees[
                debut:debut + nombre_par_page
            ]
        ]

    ids_clients = page_courante(clients, page_clients)
    ids_prospects = page_courante(prospects, page_prospects)
    ids_page = ids_clients + ids_prospects
    personnages_liste_rouge: set[int] = set()
    clients_par_id: dict[int, Client] = {}
    if ids_page:
        personnages_liste_rouge = set(db.scalars(
            select(Delit.personnage_id)
            .join(Client, Client.personnage_id == Delit.personnage_id)
            .where(
                Client.id.in_(ids_page),
                Delit.statut == "actif",
            )
            .distinct()
        ).all())
        clients_par_id = {
            client.id: client
            for client in db.scalars(
                select(Client)
                .options(selectinload(Client.personnage))
                .where(Client.id.in_(ids_page))
            ).all()
        }
    clients = [clients_par_id[client_id] for client_id in ids_clients]
    prospects = [clients_par_id[client_id] for client_id in ids_prospects]

    pagination_clients = {
        "page": page_clients,
        "nombre_pages": nombre_pages_clients,
        "total": total_clients,
    }
    pagination_prospects = {
        "page": page_prospects,
        "nombre_pages": nombre_pages_prospects,
        "total": total_prospects,
    }

    def page_url(page_type: str, numero_page: int) -> str:
        return "/clients?" + urlencode({
            "q": recherche,
            "page_clients": (
                numero_page if page_type == "clients" else page_clients
            ),
            "page_prospects": (
                numero_page if page_type == "prospects" else page_prospects
            )
        })

    for page_type, page_data in (
        ("clients", pagination_clients),
        ("prospects", pagination_prospects),
    ):
        page_data["precedent"] = (
            page_url(page_type, page_data["page"] - 1)
            if page_data["page"] > 1 else None
        )
        page_data["suivant"] = (
            page_url(page_type, page_data["page"] + 1)
            if page_data["page"] < page_data["nombre_pages"] else None
        )

    return templates.TemplateResponse(
        request=request,
        name="clients.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "clients": clients,
            "prospects": prospects,
            "nombre_commandes": nombre_commandes,
            "personnages_liste_rouge": personnages_liste_rouge,
            "pagination_clients": pagination_clients,
            "pagination_prospects": pagination_prospects,
            "q": recherche,
        }
    )


@router.get("/clients/nouveau")
def formulaire_nouveau_client(
    request: Request,
    matricule: str = "",
    nom: str = "",
    utilisateur: Utilisateur = Depends(exiger_acces_clients)
):
    return _rendre_formulaire_client(
        request,
        utilisateur,
        mode="creation",
        matricule=matricule,
        nom=nom
    )


@router.post("/clients")
def creer_client(
    request: Request,
    matricule: str = Form(...),
    nom: str = Form(""),
    description: str = Form(""),
    utilisateur: Utilisateur = Depends(exiger_acces_clients),
    db: Session = Depends(get_db)
):
    matricule = matricule.strip()
    nom = nom.strip()
    description = description.strip()
    erreur = None
    status_code = 400

    if not matricule:
        erreur = "Le matricule du personnage est obligatoire."
    elif len(matricule) > 50:
        erreur = "Le matricule ne peut pas dépasser 50 caractères."
    elif len(nom) > 100:
        erreur = "Le nom ne peut pas dépasser 100 caractères."

    personnage = None
    if erreur is None:
        personnages = db.scalars(
            select(Personnage).where(
                func.lower(Personnage.matricule) == matricule.lower()
            )
        ).all()
        if len(personnages) > 1:
            erreur = (
                "Plusieurs personnages correspondent à ce matricule sans "
                "distinction de casse. Vérifiez le registre des personnages."
            )
            status_code = 409
        elif personnages:
            personnage = personnages[0]
            if personnage.client is not None:
                erreur = "Ce personnage possède déjà un profil Client."
                status_code = 409
        elif not nom:
            erreur = (
                "Ce matricule n’existe pas encore. Le nom est obligatoire "
                "pour créer une nouvelle identité."
            )

    if erreur:
        return _rendre_formulaire_client(
            request,
            utilisateur,
            mode="creation",
            matricule=matricule,
            nom=nom,
            description=description,
            erreur=erreur,
            status_code=status_code
        )

    if personnage is None:
        personnage = Personnage(
            matricule=matricule,
            nom=nom,
            utilisateur_id=None,
            cree_par_utilisateur_id=utilisateur.id
        )

    client = Client(
        personnage=personnage,
        description=description or None
    )
    db.add(client)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _rendre_formulaire_client(
            request,
            utilisateur,
            mode="creation",
            matricule=matricule,
            nom=nom,
            description=description,
            erreur=(
                "Le matricule ou le profil Client a été créé entre-temps. "
                "Rechargez la liste avant de réessayer."
            ),
            status_code=409
        )

    return RedirectResponse(
        url=f"/clients/{client.id}",
        status_code=303
    )


@router.get("/clients/{client_id}/modifier")
def formulaire_modifier_client(
    request: Request,
    client_id: int,
    utilisateur: Utilisateur = Depends(exiger_acces_clients),
    db: Session = Depends(get_db)
):
    client = _charger_client(db, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Client introuvable.")
    return _rendre_formulaire_client(
        request,
        utilisateur,
        mode="modification",
        matricule=client.personnage.matricule,
        nom=client.personnage.nom,
        description=client.description or "",
        client_id=client.id
    )


@router.post("/clients/{client_id}/modifier")
def modifier_client(
    request: Request,
    client_id: int,
    description: str = Form(""),
    utilisateur: Utilisateur = Depends(exiger_acces_clients),
    db: Session = Depends(get_db)
):
    client = _charger_client(db, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Client introuvable.")

    client.description = description.strip() or None
    db.commit()
    return RedirectResponse(
        url=f"/clients/{client.id}",
        status_code=303
    )


@router.post("/clients/{client_id}/supprimer")
def supprimer_client(
    client_id: int,
    utilisateur: Utilisateur = Depends(exiger_acces_clients),
    db: Session = Depends(get_db)
):
    client = db.scalar(
        select(Client)
        .where(Client.id == client_id)
        .with_for_update()
    )
    if client is None:
        raise HTTPException(status_code=404, detail="Client introuvable.")

    nombre_commandes = db.scalar(
        select(func.count(Commande.id)).where(
            Commande.client_id == client_id
        )
    )
    if nombre_commandes:
        db.rollback()
        return RedirectResponse(
            url=f"/clients/{client_id}?suppression_bloquee=1",
            status_code=303
        )

    try:
        db.execute(
            update(Mission)
            .where(Mission.client_id == client_id)
            .values(client_id=None)
        )
        resultat = db.execute(
            delete(Client).where(Client.id == client_id)
        )
        if resultat.rowcount == 0:
            db.rollback()
            raise HTTPException(status_code=404, detail="Client introuvable.")
        db.commit()
    except IntegrityError:
        db.rollback()
        nombre_commandes = db.scalar(
            select(func.count(Commande.id)).where(
                Commande.client_id == client_id
            )
        )
        if nombre_commandes:
            return RedirectResponse(
                url=f"/clients/{client_id}?suppression_bloquee=1",
                status_code=303
            )
        raise

    return RedirectResponse(url="/clients", status_code=303)


@router.get("/clients/{client_id}")
def fiche_client(
    request: Request,
    client_id: int,
    suppression_bloquee: bool = False,
    utilisateur: Utilisateur = Depends(exiger_acces_clients),
    db: Session = Depends(get_db)
):
    client = _charger_client(db, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Client introuvable.")
    commandes = db.scalars(
        select(Commande)
        .options(
            selectinload(Commande.client).selectinload(Client.personnage),
            selectinload(Commande.mission),
            selectinload(Commande.coursier).selectinload(Coursier.personnage)
        )
        .where(Commande.client_id == client.id)
        .order_by(Commande.date_demande.desc(), Commande.id.desc())
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="client_detail.html",
        context={
            "utilisateur": utilisateur,
            "peut_preparer_itineraires": True,
            "peut_gerer_clients": True,
            "client": client,
            "commandes": commandes,
            "suppression_bloquee": suppression_bloquee,
            "type_personnage": (
                "Client"
                if any(
                    commande.statut in STATUTS_COMMANDE_CLIENT
                    for commande in commandes
                )
                else "Prospect"
            ),
        }
    )

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from database.connexion import get_db
from database.models import Coursier, Grade, Personnage, Utilisateur


def a_profil_coursier(utilisateur: Utilisateur, db: Session) -> bool:
    coursier_id = db.scalar(
        select(Coursier.id)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .where(Personnage.utilisateur_id == utilisateur.id)
        .limit(1)
    )
    return coursier_id is not None


def peut_preparer_itineraires(utilisateur: Utilisateur, db: Session) -> bool:
    return utilisateur.role == "admin" or (
        utilisateur.role == "coursier"
        and a_profil_coursier(utilisateur, db)
    )


def peut_gerer_affectations(
    utilisateur: Utilisateur,
    db: Session
) -> bool:
    if utilisateur.role == "admin":
        return True
    if utilisateur.role != "coursier":
        return False

    coursier_id = db.scalar(
        select(Coursier.id)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .join(Grade, Coursier.grade_id == Grade.id)
        .where(
            Personnage.utilisateur_id == utilisateur.id,
            Grade.rang.in_((1, 2, 3))
        )
        .limit(1)
    )
    return coursier_id is not None


def peut_gerer_clients(utilisateur: Utilisateur, db: Session) -> bool:
    return peut_gerer_affectations(utilisateur, db)


def peut_modifier_informations_personnage(
    utilisateur: Utilisateur,
    personnage: Personnage,
    db: Session
) -> bool:
    if utilisateur.role == "admin":
        return True
    if utilisateur.role != "coursier" or personnage.utilisateur_id != utilisateur.id:
        return False
    return peut_gerer_affectations(utilisateur, db)


def peut_acceder_commandes(utilisateur: Utilisateur, db: Session) -> bool:
    if utilisateur.role == "admin":
        return True
    if utilisateur.role != "coursier":
        return False

    coursier_id = db.scalar(
        select(Coursier.id)
        .join(Personnage, Coursier.personnage_id == Personnage.id)
        .join(Grade, Coursier.grade_id == Grade.id)
        .where(
            Personnage.utilisateur_id == utilisateur.id,
            Grade.rang <= 4
        )
        .limit(1)
    )
    return coursier_id is not None


def obtenir_utilisateur_connecte(
    request: Request,
    db: Session = Depends(get_db)
):
    """Retourne l'utilisateur connecté, ou None."""

    user_id = request.session.get("user_id")

    if user_id is None:
        return None

    utilisateur = db.get(Utilisateur, user_id)

    if utilisateur is None or not utilisateur.is_active:
        request.session.clear()
        return None

    setattr(
        utilisateur,
        "peut_acceder_commandes",
        peut_acceder_commandes(utilisateur, db)
    )
    return utilisateur


def exiger_connexion(
    utilisateur: Utilisateur = Depends(obtenir_utilisateur_connecte)
):
    """Refuse l'accès si l'utilisateur n'est pas connecté."""

    if utilisateur is None:
        raise HTTPException(
            status_code=401,
            detail="Authentification requise."
        )

    return utilisateur


def exiger_admin(
    utilisateur: Utilisateur = Depends(exiger_connexion)
):
    """Réserve l'accès aux administrateurs."""

    if utilisateur.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Accès réservé aux administrateurs."
        )

    return utilisateur


def exiger_coursier(
    utilisateur: Utilisateur = Depends(exiger_connexion)
):
    """Réserve l'accès aux coursiers."""

    if utilisateur.role != "coursier":
        raise HTTPException(
            status_code=403,
            detail="Accès réservé aux coursiers."
        )

    return utilisateur


def exiger_acces_preparation_itineraires(
    utilisateur: Utilisateur = Depends(exiger_connexion),
    db: Session = Depends(get_db)
):
    """Autorise les administrateurs et les coursiers ayant un personnage."""

    if peut_preparer_itineraires(utilisateur, db):
        return utilisateur

    raise HTTPException(
        status_code=403,
        detail="Accès réservé aux administrateurs et aux joueurs ayant un profil Coursier."
    )


def exiger_gestion_affectations(
    utilisateur: Utilisateur = Depends(exiger_connexion),
    db: Session = Depends(get_db)
):
    """Autorise les administrateurs et les coursiers de grades 1 à 3."""

    if peut_gerer_affectations(utilisateur, db):
        return utilisateur

    raise HTTPException(
        status_code=403,
        detail="Accès réservé aux administrateurs et aux joueurs ayant un profil Coursier de grade 1, 2 ou 3."
    )


def exiger_acces_clients(
    utilisateur: Utilisateur = Depends(exiger_connexion),
    db: Session = Depends(get_db)
):
    """Autorise les administrateurs et les coursiers de grades 1 à 3."""

    if peut_gerer_clients(utilisateur, db):
        return utilisateur

    raise HTTPException(
        status_code=403,
        detail="Accès réservé aux administrateurs et aux coursiers de grade 1, 2 ou 3."
    )


def exiger_acces_commandes(
    utilisateur: Utilisateur = Depends(exiger_connexion),
    db: Session = Depends(get_db)
):
    """Autorise les administrateurs et les coursiers Messager ou de grade supérieur."""

    acces = getattr(utilisateur, "peut_acceder_commandes", None)
    if acces is None:
        acces = peut_acceder_commandes(utilisateur, db)
    if acces:
        return utilisateur

    raise HTTPException(
        status_code=403,
        detail="Accès réservé aux administrateurs et aux coursiers de grade Messager ou supérieur."
    )


from getpass import getpass

from argon2 import PasswordHasher
from sqlalchemy import select

from database.connexion import SessionLocal
from database.models import Utilisateur

def creer_donnees_demo():
    hasher = PasswordHasher()

    with SessionLocal() as db:

        print("\n--- Création du coursier de démonstration ---")

        username = input("Identifiant du coursier : ").strip()
        email = input("Adresse email : ").strip().lower()

        if not username or not email:
            print("Identifiant et email obligatoires.")
            return

        utilisateur_username = db.scalar(
            select(Utilisateur).where(
                Utilisateur.username == username
            )
        )

        utilisateur_email = db.scalar(
            select(Utilisateur).where(
                Utilisateur.email == email
            )
        )

        if (
            utilisateur_username is not None
            and utilisateur_email is not None
            and utilisateur_username.id != utilisateur_email.id
        ):
            print("Cet identifiant et cet email appartiennent à deux comptes différents.")
            return

        coursier = utilisateur_username or utilisateur_email

        if coursier is not None:
            if coursier.role != "coursier":
                print("Ce compte n'est pas un coursier. Opération annulée.")
                return

            print(f"Compte coursier existant : {coursier.username}")

        else:
            password = getpass("Mot de passe du coursier : ")
            confirmation = getpass("Confirmer le mot de passe : ")

            if len(password) < 12:
                print("Le mot de passe doit contenir au moins 12 caractères.")
                return

            if password != confirmation:
                print("Les mots de passe ne correspondent pas.")
                return

            coursier = Utilisateur(
                username=username,
                email=email,
                password_hash=hasher.hash(password),
                role="coursier",
                is_active=True
            )

            db.add(coursier)
            db.flush()

            print("Compte coursier créé.")

        db.commit()

        print("\nCompte de démonstration prêt.")
        print(f"Coursier : {coursier.username}")


if __name__ == "__main__":
    creer_donnees_demo()

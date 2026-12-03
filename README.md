# Médiéval Relais

Application Python avec FastAPI, SQLAlchemy, PostgreSQL et Alembic.

Composition :
- FastAPI et ses routers pour organiser les différentes fonctionnalités.
- Les modèles SQLAlchemy qui représentent les données.
- Les connexions à PostgreSQL.
- Alembic pour faire évoluer la structure de la base.
- Les templates HTML et les fichiers JavaScript.
- Les dépendances d'authentification et les droits d'accès.
- Deux environnements de base de données : local et Render.


## Tester les espaces par rôle

Les pages `/admin` et `/coursier` exigent une session valide et le rôle
correspondant côté serveur. Les liens de navigation sont également adaptés au
rôle, mais ne remplacent pas ces contrôles.

Pour créer un compte coursier de test sur la base configurée par
`DATABASE_URL` (ou les variables locales `DB_*`), lancez :

```powershell
python -m database.seed_demo
```

Le script demande un identifiant, une adresse e-mail et un mot de passe
(12 caractères minimum), crée le compte coursier si nécessaire, puis ajoute
trois livraisons de démonstration qui lui sont attribuées. Les identifiants ne
sont pas enregistrés dans le code.

La page `/preparation-itineraires` est accessible aux administrateurs et aux
coursiers possédant un personnage avec un grade. Elle affiche uniquement la
carte Terre Neutre, hexagonale, déplaçable et zoomable à la souris. Le joueur
peut choisir un départ et une arrivée par coordonnées ou en cliquant sur les
cases, puis calculer un itinéraire optimal avec A*. Le coût d’une étape est
celui de la case d’arrivée; la case de départ n’ajoute aucun coût. Le chemin
est calculé côté client à partir des cases et coûts de terrain existants, sans
modifier la carte ni créer de données persistantes.

La page d’administration `/admin/cartes` permet de modifier et sauvegarder
les cartes Terre Neutre (100 × 100) et Enfer (36 × 36). Après mise à jour,
appliquez les migrations avec `python -m alembic upgrade head`. La page
`/preparation-itineraires` continue d’afficher uniquement Terre Neutre.

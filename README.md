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
(12 caractères minimum), puis crée le compte coursier si nécessaire. Il ne
crée plus de livraisons de démonstration. Les identifiants ne sont pas
enregistrés dans le code.

La migration `0009_remove_legacy_livraisons` supprime la table historique
`livraisons` et son contenu. Cette suppression n’est pas réversible pour les
données; un downgrade recrée une table vide.

La migration `0010_nullable_user_attributions` permet de supprimer un compte
joueur sans supprimer ses personnages, profils Client ou Coursier, missions
et affectations. Les liens au compte (propriétaire, créateur ou validateur)
sont détachés; appliquez les migrations avant d’utiliser cette suppression.

La page `/preparation-itineraires` est accessible aux administrateurs et aux
joueurs possédant au moins un profil Coursier, quel que soit son grade. La
rubrique `/clients` est accessible aux administrateurs et aux joueurs ayant
au moins un profil Coursier de rang 1, 2 ou 3. Elle permet de rechercher et
gérer les profils Client rattachés aux personnages. Les affectations de
missions sont liées aux profils Coursier; les anciennes affectations qui ne
peuvent pas être converties restent conservées comme historiques.

La page `/commandes` est accessible aux administrateurs et aux coursiers de
grade Messager ou supérieur; seuls les administrateurs peuvent créer,
modifier ou supprimer une commande. Le numéro externe est un entier unique.
Chaque commande est liée à un Client existant et peut être rattachée à une
mission de type Livraison. Le montant de l’article et les frais de livraison
sont facultatifs et exprimés en nombres entiers non négatifs. Après ajout des
commandes, appliquez la migration avec `python -m alembic upgrade head`.

La page `/preparation-itineraires` permet de choisir l’une des quatre cartes,
hexagonale, déplaçable et zoomable à la souris. Les Terres Neutres utilisent
des hexagones à pointes gauche et droite; Enfers, Paradis et Limbes utilisent
des hexagones à pointes haut et bas. Le joueur peut choisir un départ et une
arrivée par coordonnées ou en cliquant sur les cases, puis calculer un
itinéraire optimal avec A*. Le calcul est limité aux cases de la carte active;
le coût d’une étape est celui de la case d’arrivée et la case de départ
n’ajoute aucun coût. Les passages entre cartes sont gérés manuellement.

La page d’administration `/admin/cartes` permet de modifier et sauvegarder
les cartes Terres Neutres (100 × 100), Enfers, Paradis et Limbes (36 × 36).
Chaque carte conserve son orientation propre dans les deux interfaces.
Les positions des personnages peuvent être renseignées depuis leur fiche,
avec vérification des coordonnées selon le plan. Après mise à jour, appliquez
les migrations avec `python -m alembic upgrade head`.

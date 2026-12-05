import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from routers.admin import router as admin_router
from routers.admin_missions import router as admin_missions_router
from routers.affectations import router as affectations_router
from routers.auth import router as auth_router
from routers.clients import router as clients_router
from routers.commandes import router as commandes_router
from routers.pages import router as pages_router
from routers.private import router as private_router


# Application
serveur_rpg = FastAPI()


@serveur_rpg.middleware("http")
async def revalider_moteur_hexagonal(request, call_next):
    response = await call_next(request)
    if request.url.path == "/static/hex-grid.js":
        response.headers["Cache-Control"] = "no-cache"
    return response


# Clé secrète obligatoire pour signer les sessions
SESSION_SECRET = os.getenv("SESSION_SECRET")
if not SESSION_SECRET:
    raise RuntimeError("La variable SESSION_SECRET n'est pas définie.")

# Gestion des sessions
serveur_rpg.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="rpg_session",
    max_age=8 * 60 * 60,  # 8 heures
    same_site="lax",
    https_only=os.getenv("APP_ENV") == "production"
)

# Fichiers statiques et templates
serveur_rpg.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static"
)

serveur_rpg.include_router(pages_router)
serveur_rpg.include_router(auth_router)
serveur_rpg.include_router(private_router)
serveur_rpg.include_router(admin_router)
serveur_rpg.include_router(admin_missions_router)
serveur_rpg.include_router(commandes_router)
serveur_rpg.include_router(clients_router)
serveur_rpg.include_router(affectations_router)
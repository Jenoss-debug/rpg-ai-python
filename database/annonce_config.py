from pathlib import Path


STATUTS_ANNONCE = {
    "brouillon": "Brouillon",
    "publiee": "Publiée",
    "archivee": "Archivée",
}

ILLUSTRATIONS_ANNONCE = {
    "Wanted Humain": "Wanted_Humain.png",
    "Wanted Ange": "Wanted_Ange.png",
    "Wanted Demon": "Wanted_Demon.png",
    "News Enfer": "News_Enfer.png",
    "News Paradis": "News_Paradis.png",
    "News Terres Neutres": "News_Terres_Neutres.png",
    "News Advertisement": "News_Advertisement.png",
}

ILLUSTRATION_ANNONCE_PAR_DEFAUT = "LogoMR03.png"
_DOSSIER_IMAGES = Path(__file__).resolve().parent.parent / "static" / "images"


def url_illustration_annonce(valeur: str) -> str:
    fichier = ILLUSTRATIONS_ANNONCE.get(valeur)
    if fichier is None or not (_DOSSIER_IMAGES / fichier).is_file():
        fichier = ILLUSTRATION_ANNONCE_PAR_DEFAUT
    return f"/static/images/{fichier}"

CLANS = ("Humains", "Démons", "Anges", "Parias", "Portail")
PORTRAIT_DEFAULT = "/static/images/LogoMR03.png"

PORTRAITS_PAR_CLAN = {
    "Humains": {
        "Soldats": [
            f"https://www.angemoniaque.com/files/contenu/camp/terre/soldat/{index}.png"
            for index in range(1, 6)
        ],
        "Héros": [
            f"https://www.angemoniaque.com/files/contenu/camp/terre/hero/{index}.png"
            for index in range(1, 14)
        ],
    },
    "Démons": {
        "Diablotins": [
            f"https://www.angemoniaque.com/files/contenu/camp/enfer/diablotin/n/{index}.png"
            for index in range(1, 6)
        ],
        "Démons": [
            f"https://www.angemoniaque.com/files/contenu/camp/enfer/demon/{index}.png"
            for index in range(1, 14)
        ],
    },
    "Anges": {
        "Chérubins": [
            f"https://www.angemoniaque.com/files/contenu/camp/paradis/cherubin/n/{index}.png"
            for index in range(1, 6)
        ],
        "Anges": [
            f"https://www.angemoniaque.com/files/contenu/camp/paradis/ange/{index}.png"
            for index in range(1, 14)
        ],
    },
    "Parias": {
        "Parias": [
            "https://www.angemoniaque.com/files/contenu/camp/paria/paria-majeur.png",
            "https://www.angemoniaque.com/files/contenu/camp/paria/paria-mineur.png",
        ],
    },
    "Portail": {
        "Portails": [
            "https://www.angemoniaque.com/files/contenu/camp/entite/portail/1.png",
            "https://www.angemoniaque.com/files/contenu/camp/entite/portail/2.png",
            "https://www.angemoniaque.com/files/contenu/camp/entite/portail/3.png",
            "https://www.angemoniaque.com/files/contenu/camp/entite/portail/4.png",
        ],
    },
}

PORTRAIT_INITIAL = {
    "Humains": PORTRAITS_PAR_CLAN["Humains"]["Soldats"][0],
    "Démons": PORTRAITS_PAR_CLAN["Démons"]["Diablotins"][0],
    "Anges": PORTRAITS_PAR_CLAN["Anges"]["Chérubins"][0],
    "Parias": "https://www.angemoniaque.com/files/contenu/camp/paria/paria-mineur.png",
    "Portail": PORTRAITS_PAR_CLAN["Portail"]["Portails"][0],
}

PORTRAIT_BORDER_COLORS = {
    "Soldats": "#228B22",
    "Héros": "#228B22",
    "Diablotins": "#C62828",
    "Démons": "#C62828",
    "Chérubins": "#64B5F6",
    "Anges": "#64B5F6",
    "Parias": "#7E57C2",
}


def portrait_est_autorise(clan: str | None, image_url: str | None) -> bool:
    if clan not in CLANS or not image_url:
        return False
    return image_url in {
        url
        for groupe in PORTRAITS_PAR_CLAN[clan].values()
        for url in groupe
    }


def famille_portrait(image_url: str | None) -> str | None:
    if not image_url:
        return None
    for clan, groupes in PORTRAITS_PAR_CLAN.items():
        for groupe, urls in groupes.items():
            if image_url in urls:
                return groupe
    return None

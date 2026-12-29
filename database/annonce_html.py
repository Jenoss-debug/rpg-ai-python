import re

import nh3


_COULEUR_HEX = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})\Z", re.IGNORECASE)
_COULEUR_RGB = re.compile(
    r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)\Z",
    re.IGNORECASE,
)


def _nettoyer_attribut(tag: str, attribut: str, valeur: str) -> str | None:
    if attribut != "style":
        return valeur
    if tag != "span":
        return None

    couleurs: list[str] = []
    for declaration in (item.strip() for item in valeur.split(";") if item.strip()):
        propriete, separator, couleur = declaration.partition(":")
        if separator and propriete.strip().lower() == "color":
            couleurs.append(couleur.strip())
    if len(couleurs) != 1:
        return None

    couleur = couleurs[0]
    if _COULEUR_HEX.fullmatch(couleur):
        return f"color: {couleur.lower()}"

    correspondance = _COULEUR_RGB.fullmatch(couleur)
    if correspondance is None:
        return None
    composantes = tuple(int(composante) for composante in correspondance.groups())
    if any(composante > 255 for composante in composantes):
        return None
    return "color: rgb({}, {}, {})".format(*composantes)


_NETTOYEUR_DESCRIPTION = nh3.Cleaner(
    tags={
        "a",
        "b",
        "br",
        "div",
        "em",
        "i",
        "li",
        "ol",
        "p",
        "span",
        "strong",
        "u",
        "ul",
    },
    clean_content_tags={"embed", "iframe", "math", "object", "script", "style", "svg"},
    attributes={
        "a": {"href", "title"},
        "span": {"style"},
    },
    attribute_filter=_nettoyer_attribut,
    tag_attribute_values={"a": {"target": {"_blank"}}},
    url_schemes={"http", "https"},
    url_relative="deny",
    link_rel="noopener noreferrer",
    filter_style_properties={"color"},
)


def nettoyer_description_annonce(description: str | None) -> str:
    if not description:
        return ""
    return _NETTOYEUR_DESCRIPTION.clean(description)

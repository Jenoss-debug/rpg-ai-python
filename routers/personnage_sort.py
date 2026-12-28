def cle_tri_matricule(
    personnage_id: int,
    matricule: str
) -> tuple[int, int, str, int]:
    if matricule.isdecimal():
        return (0, int(matricule), matricule, personnage_id)
    return (1, 0, matricule.casefold(), personnage_id)

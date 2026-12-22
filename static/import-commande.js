const opener = document.querySelector("[data-import-commande-opener]");
const dialog = document.getElementById("import-commande-dialog");
const closeButton = dialog?.querySelector("[data-import-commande-close]");
const analyseButton = dialog?.querySelector("[data-import-commande-analyse]");
const texteInput = dialog?.querySelector("[data-import-commande-text]");
const errorMessage = dialog?.querySelector("[data-import-commande-error]");

if (
    opener instanceof HTMLButtonElement
    && dialog instanceof HTMLDialogElement
    && closeButton instanceof HTMLButtonElement
    && analyseButton instanceof HTMLButtonElement
    && texteInput instanceof HTMLTextAreaElement
    && errorMessage instanceof HTMLParagraphElement
) {
    const missionId = window.location.pathname.split("/").filter(Boolean).at(-1);

    opener.addEventListener("click", () => {
        errorMessage.textContent = "";
        texteInput.value = "";
        dialog.showModal();
        texteInput.focus();
    });

    closeButton.addEventListener("click", () => dialog.close());

    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) {
            dialog.close();
        }
    });

    analyseButton.addEventListener("click", async () => {
        errorMessage.textContent = "";
        const texte = texteInput.value.trim();
        if (!texte) {
            errorMessage.textContent = "Collez le texte de la commande avant l’analyse.";
            return;
        }

        analyseButton.disabled = true;
        try {
            const formData = new FormData();
            formData.set("texte", texte);
            formData.set("mission_id", missionId);

            const response = await fetch("/api/commandes/analyser-import", {
                method: "POST",
                body: formData,
            });
            const data = await response.json();
            if (!response.ok) {
                errorMessage.textContent =
                    data.erreur || "Impossible d’analyser cette commande.";
                return;
            }

            const params = new URLSearchParams();
            const champs = [
                "numero_commande",
                "intitule",
                "service",
                "statut",
                "client_lookup",
                "nouveau_client_nom",
                "mission_id",
                "nom_article",
                "montant_article",
                "frais_course_base",
                "frais_distance",
                "frais_livraison",
                "carte_id",
                "coord_x",
                "coord_y",
                "mot_client",
                "import_notice",
            ];
            for (const champ of champs) {
                const valeur = data[champ];
                if (valeur !== undefined && valeur !== null && valeur !== "") {
                    params.set(champ, String(valeur));
                }
            }
            if (data.creer_client_pour_personnage) {
                params.set("creer_client_pour_personnage", "true");
            }

            window.location.assign(`/commandes/nouveau?${params.toString()}`);
        } catch (error) {
            errorMessage.textContent =
                "Une erreur réseau empêche l’analyse de la commande.";
        } finally {
            analyseButton.disabled = false;
        }
    });
}

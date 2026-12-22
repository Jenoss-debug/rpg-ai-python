const opener = document.querySelector("[data-chiffrage-opener]");
const dialog = document.getElementById("chiffrage-commande-dialog");
const warningDialog = document.getElementById("chiffrage-warning-dialog");
const missionId = window.location.pathname.split("/").filter(Boolean).at(-1);

if (
    opener instanceof HTMLButtonElement
    && dialog instanceof HTMLDialogElement
    && warningDialog instanceof HTMLDialogElement
) {
    const warningCancel = warningDialog.querySelector("[data-chiffrage-warning-cancel]");
    const warningContinue = warningDialog.querySelector("[data-chiffrage-warning-continue]");
    const closeButton = dialog.querySelector("[data-chiffrage-close]");
    const saveButton = dialog.querySelector("[data-chiffrage-save]");
    const tbody = dialog.querySelector("[data-chiffrage-commandes]");
    const casesInput = dialog.querySelector("[data-chiffrage-cases]");
    const pmInput = dialog.querySelector("[data-chiffrage-pm]");
    const delayInput = dialog.querySelector("[data-chiffrage-delai]");
    const courierInput = dialog.querySelector("[data-chiffrage-coursier]");
    const couriersList = dialog.querySelector("[data-chiffrage-coursiers-list]");
    const distanceOutput = dialog.querySelector("[data-chiffrage-distance]");
    const instructionsInput = dialog.querySelector("[data-chiffrage-instructions]");
    const gainOutput = dialog.querySelector("[data-chiffrage-gain]");
    const errorOutput = dialog.querySelector("[data-chiffrage-error]");
    let tarifs = null;
    let commandes = [];

    function baseForQualification(qualification) {
        if (!tarifs) return 0;
        if (qualification === "deuxieme") {
            return tarifs.supplement_deuxieme_colis;
        }
        if (qualification === "troisieme") {
            return tarifs.supplement_troisieme_colis;
        }
        return tarifs.premier_colis;
    }

    function distanceFee() {
        if (!tarifs) return 0;
        const pm = normalizedPmValue();
        if (!Number.isFinite(pm) || pm < 0) return 0;
        return Math.round(pm / tarifs.pm_par_po);
    }

    function normalizedPmValue() {
        const value = pmInput?.value.trim();
        if (!value) return null;
        const pm = Number(value);
        if (!Number.isFinite(pm) || pm < 0) return null;
        return Math.round(pm * 2) / 2;
    }

    function refreshAmounts() {
        const distance = distanceFee();
        if (distanceOutput) distanceOutput.textContent = `${distance} PO`;
        let gain = 0;
        for (const row of tbody?.querySelectorAll("[data-commande-row]") ?? []) {
            const select = row.querySelector("[data-qualification]");
            const baseOutput = row.querySelector("[data-frais-base]");
            const base = baseForQualification(select?.value);
            if (baseOutput) baseOutput.textContent = `${base} PO`;
            gain += base + (select?.value === "premier" ? distance : 0);
        }
        if (gainOutput) gainOutput.textContent = `${gain} PO`;
    }

    async function openChiffrage() {
        errorOutput.textContent = "";
        try {
            const response = await fetch(`/api/missions/${encodeURIComponent(missionId)}/chiffrage`, {
                credentials: "same-origin",
                headers: { Accept: "application/json" },
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.detail || "Impossible de charger le chiffrage.");
            tarifs = data.tarifs;
            commandes = data.commandes;
            casesInput.value = data.nombre_cases ?? "";
            pmInput.value = data.pm_estimes ?? "";
            delayInput.value = data.delai_estime ?? "";
            courierInput.value = data.coursier_lookup ?? "";
            couriersList.replaceChildren();
            for (const courier of data.coursiers) {
                const matriculeOption = document.createElement("option");
                matriculeOption.value = courier.matricule;
                matriculeOption.label = `${courier.nom} — ${courier.matricule}`;
                couriersList.appendChild(matriculeOption);

                const nameOption = document.createElement("option");
                nameOption.value = courier.nom;
                nameOption.label = courier.matricule;
                couriersList.appendChild(nameOption);
            }
            tbody.replaceChildren();
            for (const [index, commande] of commandes.entries()) {
                const row = document.createElement("tr");
                row.dataset.commandeRow = "";
                row.dataset.commandeId = String(commande.id);
                const clientCell = document.createElement("td");
                clientCell.dataset.label = "Client";
                clientCell.textContent = commande.client || "—";

                const titleCell = document.createElement("td");
                titleCell.dataset.label = "Intitulé";
                titleCell.textContent = commande.intitule || "—";

                const amountCell = document.createElement("td");
                amountCell.dataset.label = "Montant article";
                amountCell.textContent = commande.montant_article === null
                    ? "À confirmer"
                    : `${commande.montant_article} PO`;

                const qualificationCell = document.createElement("td");
                qualificationCell.dataset.label = "Qualification";
                const select = document.createElement("select");
                select.dataset.qualification = "";
                select.add(new Option("Premier colis", "premier"));
                select.add(new Option("Deuxième colis", "deuxieme"));
                select.add(new Option("Troisième colis", "troisieme"));
                select.value = index === 0
                    ? "premier"
                    : index === 1
                        ? "deuxieme"
                        : "troisieme";
                qualificationCell.appendChild(select);

                const baseCell = document.createElement("td");
                baseCell.dataset.label = "Frais de base";
                const baseOutput = document.createElement("strong");
                baseOutput.dataset.fraisBase = "";
                const baseValue = document.createElement("span");
                baseValue.className = "chiffrage-base-value";
                baseValue.append(baseOutput, document.createTextNode(" 🪙"));
                baseCell.appendChild(baseValue);

                row.append(clientCell, titleCell, amountCell, qualificationCell, baseCell);
                tbody.appendChild(row);
            }
            refreshAmounts();
            dialog.showModal();
        } catch (error) {
            errorOutput.textContent = error instanceof Error ? error.message : "Erreur de chargement.";
            dialog.showModal();
        }
    }

    opener.addEventListener("click", () => {
        const sensitive = Array.from(dialog.querySelectorAll("[data-sensitive-status]"));
        fetch(`/api/missions/${encodeURIComponent(missionId)}/chiffrage`, {
            credentials: "same-origin",
            headers: { Accept: "application/json" },
        }).then(async (response) => {
            const data = await response.json();
            if (!response.ok) throw new Error(data.detail || "Impossible de vérifier les commandes.");
            if (data.commandes.some((commande) => [
                "devis_signe", "confiee", "refusee", "terminee", "perdue"
            ].includes(commande.statut))) {
                warningDialog.showModal();
            } else {
                openChiffrage();
            }
        }).catch((error) => {
            errorOutput.textContent = error instanceof Error ? error.message : "Erreur de chargement.";
            dialog.showModal();
        });
    });

    warningCancel?.addEventListener("click", () => warningDialog.close());
    warningContinue?.addEventListener("click", () => {
        warningDialog.close();
        openChiffrage();
    });
    closeButton?.addEventListener("click", () => dialog.close());
    casesInput?.addEventListener("input", refreshAmounts);
    pmInput?.addEventListener("input", refreshAmounts);
    pmInput?.addEventListener("change", () => {
        const pm = normalizedPmValue();
        if (pm !== null) pmInput.value = String(pm);
        refreshAmounts();
    });
    tbody?.addEventListener("change", (event) => {
        if (event.target instanceof HTMLSelectElement) refreshAmounts();
    });

    saveButton?.addEventListener("click", async () => {
        errorOutput.textContent = "";
        const pmEstimes = normalizedPmValue();
        if (pmEstimes !== null) pmInput.value = String(pmEstimes);
        const qualifications = {};
        for (const row of tbody.querySelectorAll("[data-commande-row]")) {
            qualifications[row.dataset.commandeId] = row.querySelector("[data-qualification]").value;
        }
        saveButton.disabled = true;
        try {
            const response = await fetch(`/api/missions/${encodeURIComponent(missionId)}/chiffrage`, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    Accept: "application/json",
                },
                body: JSON.stringify({
                    nombre_cases: casesInput.value === "" ? null : Number(casesInput.value),
                    pm_estimes: pmInput.value === "" ? null : pmEstimes,
                    delai_estime: delayInput.value,
                    coursier_lookup: courierInput.value,
                    qualifications,
                    instructions_livraison: instructionsInput.value,
                }),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.detail || "Impossible d’enregistrer le chiffrage.");
            dialog.close();
            window.location.reload();
        } catch (error) {
            errorOutput.textContent = error instanceof Error ? error.message : "Erreur d’enregistrement.";
        } finally {
            saveButton.disabled = false;
        }
    });
}

const message = document.querySelector("#tresorerie-message");
const totalGeneral = document.querySelector("#total-general");

function afficherMessage(text, isError = false) {
    if (!message) return;
    message.textContent = text;
    message.className = `tresorerie-message ${isError ? "is-error" : "is-success"}`;
}

async function envoyerFormulaire(form) {
    const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
    });
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.detail || "L’enregistrement a échoué.");
    }
    return data;
}

function definirModeEdition(form, editing) {
    const value = form.querySelector(".tresorerie-value");
    const input = form.querySelector('input[type="number"]');
    const row = form.closest("tr");
    const controls = row ? row.querySelector(".tresorerie-bourse-actions") : form;
    const editButton = controls.querySelector(".tresorerie-edit-button");
    const saveButton = controls.querySelector(".tresorerie-save-button");

    value.hidden = editing;
    input.hidden = !editing;
    editButton.hidden = editing;
    saveButton.hidden = !editing;

    if (editing) {
        input.focus();
    }
}

document.querySelectorAll(".tresorerie-solde-form").forEach((form) => {
    const value = form.querySelector(".tresorerie-value");
    const input = form.querySelector('input[type="number"]');
    const row = form.closest("tr");
    const controls = row ? row.querySelector(".tresorerie-bourse-actions") : form;
    const editButton = controls.querySelector(".tresorerie-edit-button");

    editButton.addEventListener("click", () => definirModeEdition(form, true));

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        try {
            const data = await envoyerFormulaire(form);
            value.textContent = `${data.solde_po} 🪙`;
            input.value = data.solde_po;
            definirModeEdition(form, false);
            if (totalGeneral && data.total_general !== undefined) {
                totalGeneral.textContent = `${data.total_general} 🪙`;
            }
            afficherMessage(data.message);
        } catch (error) {
            afficherMessage(error.message, true);
        }
    });
});

const formJourDePaye = document.querySelector("#form-jour-de-paye");

formJourDePaye?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const bouton = formJourDePaye.querySelector('button[type="submit"]');
    const controlesSoldes = [
        ...document.querySelectorAll(
            ".tresorerie-solde-form input, .tresorerie-solde-form button, " +
            ".tresorerie-bourse-actions button"
        ),
    ];
    bouton.disabled = true;
    controlesSoldes.forEach((controle) => {
        controle.disabled = true;
    });

    try {
        const data = await envoyerFormulaire(formJourDePaye);
        data.bourses.forEach((bourse) => {
            const formBourse = document.querySelector(
                `#form-bourse-${bourse.personnage_id}`
            );
            if (!formBourse) return;

            formBourse.querySelector(".tresorerie-value").textContent =
                `${bourse.solde_po} 🪙`;
            formBourse.querySelector('input[type="number"]').value =
                bourse.solde_po;
            definirModeEdition(formBourse, false);
        });
        if (totalGeneral) {
            totalGeneral.textContent = `${data.total_general} 🪙`;
        }
        afficherMessage(data.message);
    } catch (error) {
        afficherMessage(error.message, true);
    } finally {
        bouton.disabled = false;
        controlesSoldes.forEach((controle) => {
            controle.disabled = false;
        });
    }
});

const formParametres = document.querySelector("#form-parametres");
const champsTarifaires = [...document.querySelectorAll(".tresorerie-tarif-field")];

champsTarifaires.forEach((field) => {
    const editButton = field.querySelector(".tresorerie-edit-button");
    editButton.addEventListener("click", () => {
        const value = field.querySelector(".tresorerie-value");
        const input = field.querySelector('input[type="number"]');
        const saveButton = field.querySelector(".tresorerie-save-button");
        value.hidden = true;
        input.hidden = false;
        editButton.hidden = true;
        saveButton.hidden = false;
        input.focus();
    });
});

formParametres?.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
        const data = await envoyerFormulaire(formParametres);
        const savedValues = {
            premier_colis: data.premier_colis,
            supplement_deuxieme_colis: data.supplement_deuxieme_colis,
            supplement_troisieme_colis: data.supplement_troisieme_colis,
            pm_par_po: data.pm_par_po,
        };
        champsTarifaires.forEach((field) => {
            const input = field.querySelector('input[type="number"]');
            const value = field.querySelector(".tresorerie-value");
            const editButton = field.querySelector(".tresorerie-edit-button");
            const saveButton = field.querySelector(".tresorerie-save-button");
            const savedValue = savedValues[input.name];
            input.value = savedValue;
            value.textContent = input.name === "pm_par_po"
                ? String(savedValue)
                : `${savedValue} 🪙`;
            value.hidden = false;
            input.hidden = true;
            editButton.hidden = false;
            saveButton.hidden = true;
        });
        afficherMessage(data.message);
    } catch (error) {
        afficherMessage(error.message, true);
    }
});

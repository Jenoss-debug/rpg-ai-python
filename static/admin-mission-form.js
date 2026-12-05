const typeMission = document.getElementById("type_mission_id");
const conditionalFields = document.querySelectorAll("[data-hide-for-special-types]");

if (!(typeMission instanceof HTMLSelectElement) || conditionalFields.length !== 2) {
    throw new Error("Les contrôles conditionnels du formulaire de mission sont absents.");
}

function updateTypeSpecificFields() {
    const selectedOption = typeMission.selectedOptions[0];
    const typeCode = selectedOption?.dataset.typeCode;
    const hideFields = ["livraison", "gestion_secteur", "recrutement"].includes(typeCode);

    conditionalFields.forEach((field) => {
        field.hidden = hideFields;
    });
}

typeMission.addEventListener("change", updateTypeSpecificFields);
updateTypeSpecificFields();

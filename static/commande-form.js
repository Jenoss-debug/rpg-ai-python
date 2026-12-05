const serviceSelect = document.getElementById("service");
const pointRendezvousFields = document.getElementById("point-rendezvous-fields");

if (!(serviceSelect instanceof HTMLSelectElement) || !(pointRendezvousFields instanceof HTMLFieldSetElement)) {
    throw new Error("Les contrôles du formulaire de commande sont absents.");
}

function updatePointRendezvousVisibility() {
    pointRendezvousFields.hidden = serviceSelect.value === "pret";
}

serviceSelect.addEventListener("change", updatePointRendezvousVisibility);
updatePointRendezvousVisibility();

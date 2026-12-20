const dialog = document.getElementById("delete-trajet-dialog");
const deleteForm = document.getElementById("delete-trajet-form");
const trajetName = document.getElementById("delete-trajet-name");

if (!dialog || !deleteForm || !trajetName) {
    throw new Error("La confirmation de suppression des trajets est absente.");
}

document.querySelectorAll("[data-delete-trajet]").forEach((button) => {
    button.addEventListener("click", () => {
        deleteForm.action = button.dataset.action;
        trajetName.textContent = button.dataset.name;
        dialog.showModal();
    });
});

const deleteCommandDialog = document.getElementById("delete-command-dialog");
const deleteCommandForm = document.getElementById("delete-command-form");
const deleteCommandNumber = document.getElementById("delete-command-number");

if (
    !(deleteCommandDialog instanceof HTMLDialogElement) ||
    !(deleteCommandForm instanceof HTMLFormElement) ||
    !deleteCommandNumber
) {
    throw new Error("La confirmation de suppression des commandes est absente.");
}

document.querySelectorAll("[data-delete-command]").forEach((button) => {
    button.addEventListener("click", () => {
        deleteCommandForm.action = button.dataset.action;
        deleteCommandNumber.textContent = button.dataset.number;
        deleteCommandDialog.showModal();
    });
});

document.querySelectorAll(".assignment-date-form").forEach((form) => {
    const saveButton = document.querySelector(
        `button[form="${form.id}"][data-save-assignment-dates]`
    );
    const dateInputs = form.querySelectorAll(".assignment-date-input");

    if (!(saveButton instanceof HTMLButtonElement)) {
        throw new Error("Le bouton d’enregistrement des dates d’affectation est absent.");
    }

    const updateSaveButton = () => {
        saveButton.hidden = !Array.from(dateInputs).some(
            (input) => input.value !== input.dataset.originalDate
        );
    };

    dateInputs.forEach((input) => input.addEventListener("input", updateSaveButton));
    dateInputs.forEach((input) => input.addEventListener("change", updateSaveButton));
});

document.querySelectorAll(".mission-assignments").forEach((section) => {
    const openButton = section.querySelector("[data-open-assignment-editor]");
    const list = section.querySelector("[data-assignment-list]");
    const editor = section.querySelector("[data-assignment-editor]");
    const compatible = section.querySelector("[data-compatible-couriers]");
    const assigned = section.querySelector("[data-assigned-couriers]");
    const form = section.querySelector("[data-assignment-form]");

    const moveSelected = (source, destination) => {
        Array.from(source.selectedOptions).forEach((option) => {
            option.selected = false;
            destination.append(option);
        });
    };

    openButton.addEventListener("click", () => {
        list.hidden = true;
        openButton.hidden = true;
        editor.hidden = false;
    });

    section.querySelector("[data-assign-couriers]").addEventListener("click", () => {
        moveSelected(compatible, assigned);
    });
    section.querySelector("[data-unassign-couriers]").addEventListener("click", () => {
        moveSelected(assigned, compatible);
    });
    section.querySelector("[data-cancel-assignment-editor]").addEventListener("click", () => {
        editor.hidden = true;
        openButton.hidden = false;
        list.hidden = false;
    });
    form.addEventListener("submit", () => {
        Array.from(assigned.options).forEach((option) => {
            option.selected = true;
        });
    });
});

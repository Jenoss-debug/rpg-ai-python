const missionFilterForm = document.getElementById("mission-filter-form");
const missionFilters = document.querySelectorAll("select[data-mission-filter]");

if (!(missionFilterForm instanceof HTMLFormElement) || missionFilters.length !== 3) {
    throw new Error("Les contrôles de filtrage des missions sont absents.");
}

missionFilters.forEach((filter) => {
    filter.addEventListener("change", () => {
        missionFilterForm.elements.namedItem("page_traitement").value = "1";
        missionFilterForm.elements.namedItem("page_terminees").value = "1";
        missionFilterForm.requestSubmit();
    });
});

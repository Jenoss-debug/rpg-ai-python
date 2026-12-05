const missionFilters = document.querySelectorAll("select[data-mission-filter]");
const missionRows = document.querySelectorAll("tr[data-mission-row]");
const emptyFilterResult = document.getElementById("mission-filter-empty");

if (missionFilters.length !== 3 || missionRows.length === 0 || !emptyFilterResult) {
    throw new Error("Les contrôles de filtrage des missions sont absents.");
}

function filterMissions() {
    let visibleRows = 0;

    missionRows.forEach((row) => {
        const matches = Array.from(missionFilters).every((filter) => {
            const selectedValue = filter.value;
            const rowValue = row.dataset[filter.dataset.missionFilter];
            return !selectedValue || selectedValue === rowValue;
        });

        row.hidden = !matches;
        if (matches) {
            visibleRows += 1;
        }
    });

    emptyFilterResult.hidden = visibleRows !== 0;
}

missionFilters.forEach((filter) => {
    filter.addEventListener("change", filterMissions);
});

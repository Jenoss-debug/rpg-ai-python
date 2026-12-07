const missionFilters = document.querySelectorAll("select[data-mission-filter]");
const missionRows = document.querySelectorAll("tr[data-mission-row]");
const emptyFilterResult = document.getElementById("mission-filter-empty");
const missionEstimationsTotal = document.getElementById("mission-estimations-total");
const missionGainsTotal = document.getElementById("mission-gains-total");

if (missionFilters.length !== 3 || missionRows.length === 0 || !emptyFilterResult
    || !missionEstimationsTotal || !missionGainsTotal) {
    throw new Error("Les contrôles de filtrage des missions sont absents.");
}

function filterMissions() {
    let visibleRows = 0;
    let visibleEstimations = 0;
    let visibleGains = 0;

    missionRows.forEach((row) => {
        const matches = Array.from(missionFilters).every((filter) => {
            const selectedValue = filter.value;
            const rowValue = row.dataset[filter.dataset.missionFilter];
            return !selectedValue || selectedValue === rowValue;
        });

        row.hidden = !matches;
        if (matches) {
            visibleRows += 1;
            visibleEstimations += Number(row.dataset.missionEstimation);
            visibleGains += Number(row.dataset.missionGain);
        }
    });

    emptyFilterResult.hidden = visibleRows !== 0;
    missionEstimationsTotal.textContent = String(visibleEstimations);
    missionGainsTotal.textContent = String(visibleGains);
    missionGainsTotal.classList.toggle(
        "mission-totals__collected-value--negative",
        visibleGains < 0
    );
    missionGainsTotal.classList.toggle(
        "mission-totals__collected-value--positive",
        visibleGains >= 0
    );
}

missionFilters.forEach((filter) => {
    filter.addEventListener("change", filterMissions);
});

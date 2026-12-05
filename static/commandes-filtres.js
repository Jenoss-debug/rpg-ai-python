const orderFilters = document.querySelectorAll("select[data-order-filter]");
const orderRows = document.querySelectorAll("tr[data-order-row]");
const emptyFilterResult = document.getElementById("order-filter-empty");

if (orderFilters.length !== 4 || orderRows.length === 0 || !emptyFilterResult) {
    throw new Error("Les contrôles de filtrage des commandes sont absents.");
}

function filterOrders() {
    let visibleRows = 0;

    orderRows.forEach((row) => {
        const matches = Array.from(orderFilters).every((filter) => {
            const selectedValue = filter.value;
            const rowValue = row.dataset[filter.dataset.orderFilter];
            return !selectedValue || selectedValue === rowValue;
        });

        row.hidden = !matches;
        if (matches) {
            visibleRows += 1;
        }
    });

    emptyFilterResult.hidden = visibleRows !== 0;
}

orderFilters.forEach((filter) => {
    filter.addEventListener("change", filterOrders);
});
